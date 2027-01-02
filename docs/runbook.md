# Runbook

Full version: task T027. This part covers the first launch.

## First launch

1. Finish T001 by hand: root MFA, an admin user with MFA.
2. Log in as that user, then check the account (read-only):

   ```bash
   scripts/preflight.sh
   ```

3. Create the permanent resources: state bucket, OIDC provider, CI roles, ECR, LLM key
   secrets, budget, CloudTrail. The alert address goes into a file that git ignores:

   ```bash
   echo 'alert_email = "you@example.com"' > infra/bootstrap/local.auto.tfvars
   ```

   ```bash
   terraform -chdir=infra/bootstrap init
   terraform -chdir=infra/bootstrap apply
   ```

4. Connect the environment to the state bucket and review the plan:

   ```bash
   terraform -chdir=infra/envs/dev init -reconfigure -backend-config="bucket=$(terraform -chdir=infra/bootstrap output -raw state_bucket)"
   terraform -chdir=infra/envs/dev plan -out=dev.tfplan
   ```

5. Start and stop the environment as described below.

## Every day

```bash
scripts/morning-up.sh
```

Shows the plan, asks, creates `envs/dev` and waits until `/api/healthz` answers.
**Billing starts here**, about $0.19 an hour. The services run stubs until CI deploys
real images. The URL is new every time.

```bash
scripts/smoke.sh
```

Checks the running environment from outside. With a Cognito access token in `XOP_TOKEN`
it also sends one chat message. Tokens come only from the login page and live one hour.

```bash
scripts/nightly-down.sh
```

Destroys the environment, **including the database and the Cognito users**, then asks
AWS directly whether anything billable is left. Exit code 0 means nothing is.

- `--yes` skips the question.
- Both are safe to run again after a failure. `morning-up.sh` creates again what failed
  and refuses if something that works would be destroyed.
- `ExpiredToken` in the middle of a run: the AWS login ran out. Check it with
  `aws sts get-caller-identity`, log in again if needed (`aws login`), run the script again.
- `WARN AWS rejected a request` during an apply: Terraform may be retrying it in
  silence. If the same resource stays at `Still creating...`, press Ctrl+C once and wait.

## Monitoring

`terraform -chdir=infra/envs/dev output -raw dashboard_url` opens the dashboard. The
charts for LLM, tools and streams stay empty until the services send their metrics.

| Alarm | Fires when |
|---|---|
| `xop-dev-api-5xx` | at least 20 errors and more than 5 % of requests in 5 minutes |
| `xop-dev-api-p95` | `chat-api` p95 above 3 s in 3 of 5 minutes |
| `xop-dev-llm-cost` | LLM calls above $1 in an hour |

They write to the SNS topic `xop-alerts` from `infra/bootstrap`, which sends an email to
`alert_email`. Confirm the subscription once with the link in the first email. There is
no email when an alarm ends.

## Cost by component

Only the management account of the AWS organization can activate cost allocation tags.
Log in there once: Billing and Cost Management → Cost allocation tags → select
`component` and `project` → Activate. A tag appears in that list up to 24 hours after it
was first used, and activation takes up to 24 hours more. Costs from before the
activation stay without tags, so do this before the experiments (006).

## GitHub Actions

Workflows log in to AWS with the roles from `infra/bootstrap`, without stored keys. Set
one repository secret, `AWS_ACCOUNT_ID` (Settings → Secrets and variables → Actions).
It is not a credential, but as a secret it is hidden in the public logs.

A pull request that changes `infra/` gets a comment with the plan for `envs/dev`. While
the environment is destroyed, the plan lists every resource as new.

### Deploys

A merge to `main` that changes a service or the web app builds the changed images,
runs the migrations and updates MCP servers → `registry-api` → `chat-api`, then the web
app. Each step waits for the one before; if new tasks are unhealthy, ECS puts the old
version back and the workflow fails.

While `dev` is destroyed, only the images are built. A new environment starts with
stubs, so after `morning-up.sh` start the deploy by hand:

```bash
gh workflow run deploy.yml --ref main
```

To undo a bad version, revert its commit on `main`. Migrations are not undone.

## If something fails

- Keep the Mac on power with the lid open: sleep breaks a running apply or destroy
  (`Signature expired`, `no such host`), and what is left keeps costing money.
  Run the same script again.
- Valkey ends in `create-failed`: the reason is in
  `aws elasticache describe-events --duration 60`. "You do not have permissions to
  create a VPC endpoint" although you are an administrator: the login session is too
  old (seen on a session of four days; a new one fixed it). Sign out of the AWS console
  and in again, run `aws logout` and `aws login`, then start again.
- `Error acquiring the state lock` after a crash: check that no Terraform is running
  anywhere, then `terraform -chdir=infra/envs/dev force-unlock <ID from the error>`.
- `Still creating...` for much longer than usual: Terraform may be retrying a request
  that AWS rejects. Look for the real error in CloudTrail event history.
- An apply that stops halfway leaves billable resources. Fix and re-apply, or run destroy.
- A saved plan may contain sensitive values: `*.tfplan` is git-ignored, do not share it.
