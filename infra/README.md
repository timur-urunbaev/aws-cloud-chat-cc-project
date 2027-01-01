# Infrastructure

| Path | State | Applied |
|---|---|---|
| `bootstrap/` | local | once per AWS account |
| `envs/dev/` | S3, native lockfile | every deploy, destroyed nightly |

## First run

```bash
cd infra/bootstrap
terraform init
terraform apply

cd ../envs/dev
terraform init -backend-config="bucket=$(terraform -chdir=../../bootstrap output -raw state_bucket)"
terraform plan
```

`bootstrap/terraform.tfstate` stays on the machine that ran it and is not
committed. If it is lost, re-import the bucket, the OIDC provider and the ECR
repositories.

ECR lives in `bootstrap/` so that images survive the nightly destroy of `envs/dev`.

## LLM keys

Set once, after `bootstrap/`. Paste the key, press Enter, then Ctrl-D:

```bash
aws secretsmanager put-secret-value --region ap-south-1 --secret-id xop/llm/anthropic --secret-string file:///dev/stdin
```

`xop/llm/openai` is needed later, with the fallback (001 T030). Then set `llm_provider = "anthropic"` in `envs/dev`. The
default `mock` needs no keys.

## Before the first apply of envs/dev

Run `scripts/preflight.sh`. It cannot check one thing: ElastiCache Serverless may not
be offered in every AZ, and AWS does not document which. If creating the cache fails
because of an AZ, add its zone id to `excluded_az_ids`; this rebuilds the subnets.

## Checks (same as CI)

```bash
terraform fmt -check -recursive infra
terraform -chdir=infra/envs/dev init -backend=false && terraform -chdir=infra/envs/dev validate
for d in infra/bootstrap infra/envs/dev infra/modules/*; do terraform -chdir="$d" init -backend=false && terraform -chdir="$d" test; done
tflint --init --config="$PWD/infra/.tflint.hcl"
tflint --recursive --chdir=infra --config="$PWD/infra/.tflint.hcl"
```
