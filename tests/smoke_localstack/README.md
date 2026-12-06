# LocalStack smoke test coverage

Informational only — **never** a required gate. `terraform validate`/`plan`
(Phase 1) are the real, required gate and need no emulator. These tests are
skipped by default (see `conftest.py`) and are never referenced from
`.github/workflows/ci.yml`.

## Running it

Needs Docker and a LocalStack auth token (confirmed first-hand in Phase 2.2:
`localstack/localstack:latest` now refuses to start without
`LOCALSTACK_AUTH_TOKEN` — the free Community image's "just works" days are
over, per the caveat in `phase.md`). Get a token from
<https://app.localstack.cloud>, then:

```bash
docker run -d --name skyhop-localstack -p 4566:4566 \
  -e LOCALSTACK_AUTH_TOKEN=<your token> \
  localstack/localstack:latest

SKYHOP_LOCALSTACK_ENDPOINT=http://localhost:4566 uv run pytest tests/smoke_localstack
```

## Covered here (`test_apply.py`)

`aws_vpc`, `aws_subnet`, `aws_security_group`, `aws_s3_bucket`, `aws_instance`
— the subset LocalStack's community feature set emulates well enough for a
real `apply`/`destroy` round trip to mean something.

## Not covered — known emulation gaps

Left out of `LOCALSTACK_FRIENDLY_TERRAFORM_TYPES` on purpose, so nobody loses
time chasing what's actually a LocalStack limitation rather than a bug in
Skyhop's own generated Terraform:

- **`aws_db_instance` (RDS)** — only partially emulated in LocalStack's free
  tier; instance lifecycle and many engine-specific behaviors need the Pro
  tier or don't work at all.
- **`aws_route53_zone`** — partial; zone creation works but most DNS
  resolution/propagation behavior is not meaningfully emulated.
- **`aws_iam_role`** — accepted and stored, but trust-policy evaluation is
  simplified; a role "working" here is not evidence it's semantically correct
  against real AWS IAM.

If `terraform plan`/`validate` pass but a LocalStack apply fails for one of
these, that is expected and not a regression — it belongs in this list, not
in a bug report against Skyhop's emitter or mapper.
