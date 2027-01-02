# Xop website

React + Vite. Specification: `specs/004-web-ui`.

```bash
./scripts/web-local.sh            # chat-api with test replies and the site at http://localhost:5173
./scripts/web-local.sh --claude   # the same with real Claude; needs an AWS login
```

Without the `VITE_COGNITO_*` variables the site has a local sign-in by name. It works only with `AUTH_MODE=dev`, which
chat-api refuses in AWS. The deploy sets the variables from Terraform.

In `web/`:

| Command                          | What it does                                                                                                   |
| -------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `npm run lint`, `npm run format` | ESLint and Prettier                                                                                            |
| `npm test`                       | unit tests                                                                                                     |
| `npm run e2e`                    | tests in the installed Chrome, 1440 and 390 px wide; needs `docker compose up -d chat-api` with the mock model |
| `npm run build`                  | type check and `dist/`                                                                                         |

A reply in progress lives in `src/state/chatStore.ts`, everything saved in the TanStack Query cache (`src/api/queries.ts`).
