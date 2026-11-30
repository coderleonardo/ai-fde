# AWS Emulator setup

Local emulator of AWS service APIs, served over HTTPS on `127.0.0.1:9297`. State is in
memory only (gone when the process stops), one account (`000000000000`), not for production.

Verified for this machine: Ubuntu x86_64, glibc 2.31 (≥ 2.17 required), port 9297 free,
AWS CLI 2.42.5 present. Latest release at setup time: `v1.0.824`.

## 1. Install (needs sudo — run this yourself)

```bash
deb=$(mktemp -d)/aws-emulator.deb
curl -fsSLo "$deb" https://downloads.aws.com/aws-emulator/packages/aws-emulator/LTS/latest/aws-emulator_amd64.deb
sudo apt-get install -y "$deb"
export PATH=/opt/aws-emulator/bin:$PATH   # ask before adding to ~/.bashrc
aws-emulator -v                           # prints Version, Release date, Commit
```

Always install `LTS/latest/`; don't pin a version (security fixes and new coverage ship
only in the latest release).

## 2. Start (background, telemetry off)

```bash
mkdir -p ~/.aws/emulator
nohup aws-emulator -p 9297 -t off > ~/.aws/emulator/9297.log 2>&1 &
```

- `-t off` turns off telemetry. Telemetry is **on by default**; drop `-t off` to keep it on.
- Each start writes to `~/.aws/emulator/9297/`: `config`, `emulator_credentials`, `ca.pem`
  (all new on every start). Never commit these.

Wait until it is up:

```bash
for i in $(seq 1 30); do
  curl -sf --cacert ~/.aws/emulator/9297/ca.pem https://127.0.0.1:9297/__admin/health && break
  sleep 1
done
# expect: ok
```

## 3. Point your project at it

Write the connect env file once:

```bash
cat > ~/.aws/emulator/9297.env <<'EOF'
export AWS_ENDPOINT_URL=https://127.0.0.1:9297
export AWS_SHARED_CREDENTIALS_FILE=$HOME/.aws/emulator/9297/emulator_credentials
export AWS_CONFIG_FILE=$HOME/.aws/emulator/9297/config
export AWS_EC2_METADATA_DISABLED=true
export AWS_REGION=us-east-1
export AWS_DEFAULT_REGION=us-east-1
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_PROFILE AWS_DEFAULT_PROFILE \
  AWS_WEB_IDENTITY_TOKEN_FILE AWS_ROLE_ARN AWS_ROLE_SESSION_NAME AWS_CONTAINER_CREDENTIALS_RELATIVE_URI \
  AWS_CONTAINER_CREDENTIALS_FULL_URI AWS_CONTAINER_AUTHORIZATION_TOKEN
export AWS_CA_BUNDLE=$HOME/.aws/emulator/9297/ca.pem
export NODE_EXTRA_CA_CERTS=$HOME/.aws/emulator/9297/ca.pem
export AWS_PAGER=""
EOF
```

Every client must trust the emulator's `ca.pem`, and each one reads it from its own place:

| Client | Reads the certificate from |
|---|---|
| AWS CLI, Python (boto3) | `AWS_CA_BUNDLE` (or `ca_bundle` in `config`) |
| Node.js tools: the AgentCore CLI, the CDK, the JavaScript SDK | `NODE_EXTRA_CA_CERTS` only |

Without `NODE_EXTRA_CA_CERTS`, Node tools fail with `self-signed certificate` (see
[Troubleshooting](#troubleshooting)).

Then run any AWS CLI or SDK code in a subshell that sources it, so nothing leaks into your
normal shell:

```bash
( . ~/.aws/emulator/9297.env && aws sts get-caller-identity )
```

In this repo the only real AWS consumer is `monitor.py` (boto3 → STS/Budgets/Cost Explorer);
it reads the standard AWS env vars, so the same subshell points it at the emulator:

```bash
( . ~/.aws/emulator/9297.env && uv run monitor.py )
```

> Note: `monitor.py` uses AWS Budgets and Cost Explorer; whether those operations work on the
> installed build is answered by the emulator compatibility check, not assumed here.

## 4. Verify

```bash
( . ~/.aws/emulator/9297.env
  aws sts get-caller-identity --query Account --output text          # 000000000000
  Q=$(aws sqs create-queue --queue-name smoke --query QueueUrl --output text)
  aws sqs send-message --queue-url "$Q" --message-body hello
  aws sqs receive-message --queue-url "$Q" --query 'Messages[0].Body' --output text   # hello
)
```

Account `000000000000` means you're hitting the emulator. Any other account means real AWS —
stop and re-check the env file.

## Using the emulator

The one rule: run AWS code in a subshell that sources the env file, so your real credentials
stay untouched. If identity ever shows an account other than `000000000000`, you're hitting
real AWS — stop and re-source the file.

### From the AWS CLI

```bash
( . ~/.aws/emulator/9297.env
  aws s3 mb s3://my-bucket
  echo hello > /tmp/f.txt && aws s3 cp /tmp/f.txt s3://my-bucket/f.txt
  aws s3 ls s3://my-bucket/
  aws dynamodb create-table --table-name claims \
    --attribute-definitions AttributeName=id,AttributeType=S \
    --key-schema AttributeName=id,KeyType=HASH \
    --billing-mode PAY_PER_REQUEST
)
```

### From Python (boto3)

boto3 reads the same env vars, so no code changes — just run under the sourced file:

```bash
( . ~/.aws/emulator/9297.env && python - <<'PY'
import boto3
s3 = boto3.client("s3")
s3.create_bucket(Bucket="demo")
print([b["Name"] for b in s3.list_buckets()["Buckets"]])
PY
)
```

### From Node.js tools (AgentCore CLI, CDK)

The AgentCore CLI and the CDK use the JavaScript SDK, which reads `AWS_ENDPOINT_URL`, the
credentials and the region from the same variables. The one extra is the certificate, which Node
takes only from `NODE_EXTRA_CA_CERTS`:

```bash
( . ~/.aws/emulator/9297.env && agentcore deploy )
```

Never use `NODE_TLS_REJECT_UNAUTHORIZED=0` instead: it turns off certificate checks for every
connection Node makes, including any to real AWS.

### In tests

Source the env file at the top of the test script, or set the same vars in a pytest fixture
before any client is created. State is in memory only, so restarting the emulator gives each
run a clean account — no teardown needed.

### Good for / not for

Good for: developing and testing code that calls AWS with no real account, credentials or
cost; fast disposable state; CI and local integration tests.

Not for (by design): production traffic or real data; testing IAM policies, bucket policies or
cross-account / cross-Region access (it keeps one account and one Region, and doesn't check
permissions faithfully: it allows most requests signed with its own keys, but can also deny
one that AWS allows, as the KMS case in [AgentCore CLI on the emulator](#agentcore-cli-on-the-emulator-week-3-day-4)
shows); anything needing durability (state vanishes on stop).

### Coverage is per build

The emulator does not implement every AWS operation. A call to an unsupported one returns
`NotImplemented` (HTTP 501) — a coverage gap in the installed build, not a misconfiguration.
To know whether a repo, app or a specific operation works, run the emulator compatibility
check rather than assuming. In this repo, `monitor.py` uses Budgets and Cost Explorer, which
are worth checking before relying on them.

## Helper scripts and global auto-point

Three helper scripts in `tools/` make day-to-day use easy. Each AWS connection lives in
**one shell**: a shell is either on the emulator or on real AWS, and the two never mix. That is
deliberate — it stops a real deploy from hitting the emulator, or the reverse.

| Script | What it does | How you'd use it |
|---|---|---|
| `aws-emulator-on.sh` | Starts the emulator if it isn't running, then points **this shell** at it | `source tools/aws-emulator-on.sh` |
| `aws-emulator-off.sh` | Unsets the vars so **this shell** goes back to real AWS (does not stop the emulator) | `source tools/aws-emulator-off.sh` |
| `aws-emulator-global.sh` | Sourced from `~/.bashrc` so **every new terminal** auto-starts and auto-points at the emulator | see "Global" below |

`aws-emulator-on.sh` and `aws-emulator-global.sh` set the same variables as the env file in step 3,
`NODE_EXTRA_CA_CERTS` included, and `aws-emulator-off.sh` unsets them all.

### Aliases (opt-in per terminal)

These are in `~/.bashrc`, so they work in every new terminal. They don't change anything on
their own — you run them when you want to switch a shell:

```bash
alias aws-emu='source ~/Desktop/courses/udemy-ai-fde/tools/aws-emulator-on.sh'
alias aws-emu-off='source ~/Desktop/courses/udemy-ai-fde/tools/aws-emulator-off.sh'
```

- `aws-emu` — switch the current shell to the emulator (starts it if needed).
- `aws-emu-off` — switch the current shell back to real AWS.

Terminals where you run neither stay on real AWS. This is the recommended mode: emulator vs.
real AWS is an explicit, per-shell choice.

### Global (every new terminal auto-points at the emulator)

This line in `~/.bashrc` makes **every new interactive terminal** start the emulator (if needed)
and point at it automatically, no command required:

```bash
source ~/Desktop/courses/udemy-ai-fde/tools/aws-emulator-global.sh
```

The global script only acts on interactive shells and waits at most ~3s for health, so a
missing or slow emulator can't hang terminal startup.

Trade-offs to know with global on:

- If the emulator isn't running, AWS commands fail in every new shell until it starts.
- It's easy to forget you're on the emulator; a command meant for real AWS silently hits the
  emulator (and sees none of your real resources), or the reverse.
- Reaching real AWS now takes an explicit `aws-emu-off` in that shell.

**To turn global off**, comment out or delete that `source` line in `~/.bashrc`. The `aws-emu`
and `aws-emu-off` aliases stay, so you're back to opt-in mode.

### Switching back to real AWS

Any of these returns you to your official account:

- Open a **new terminal** (if global is off) — it was never pointed at the emulator.
- Run `aws-emu-off` (or `source tools/aws-emulator-off.sh`) in the current shell.
- Comment out the global `source` line for a permanent change.

Always confirm which account a shell is on before a real deploy or teardown:

```bash
aws sts get-caller-identity --query Account --output text
# 000000000000  = emulator
# any other id  = your real AWS account
```

> Week 3 of the course deploys to **real** AWS, which bills your account. With global on, run
> `aws-emu-off` and confirm the account shows your real one before any deploy or teardown.

## AgentCore CLI on the emulator (Week 3 Day 4)

Tested on 2026-11-30 with emulator `1.0.824` and AgentCore CLI `1.3.0`, deploying the
`agent-python-minimal` hello world (`agentcore create --name hellolab --template
agent-python-minimal`), in a shell pointed at the emulator.

| Step | Result on the emulator |
|---|---|
| `agentcore deploy`: resolve the account | works once `NODE_EXTRA_CA_CERTS` is set |
| `agentcore deploy`: CDK bootstrap (`CDKToolkit`), template upload | works |
| `agentcore deploy`: create the `AgentCore-hellolab-default` stack | fails on `kms:Decrypt`; works after the workaround below |
| Runtime and its `DEFAULT` endpoint | created, status `READY` |
| `agentcore invoke` (InvokeAgentRuntime) | **fails**: the emulator can't read the agent's code zip from S3 |

So the emulator can check that an AgentCore project **deploys**, but not that the agent **runs**.
To run the agent, use `agentcore dev` on your laptop, or real AWS.

### Workaround for the `kms:Decrypt` error on deploy

The bootstrap bucket is encrypted with the CDK's own KMS key. Its key policy lets anyone in the
account decrypt through S3 (a `kms:ViaService` / `kms:CallerAccount` condition), which AWS
allows, but the emulator doesn't apply that condition when CloudFormation reads the template.
On the emulator only, add a statement that lets the account decrypt, then deploy again:

```bash
( . ~/.aws/emulator/9297.env
  [ "$(aws sts get-caller-identity --query Account --output text)" = 000000000000 ] || exit 1
  KEY=$(aws s3api get-bucket-encryption --bucket cdk-hnb659fds-assets-000000000000-us-east-1 \
    --query 'ServerSideEncryptionConfiguration.Rules[0].ApplyServerSideEncryptionByDefault.KMSMasterKeyID' --output text)
  POLICY=$(mktemp)
  aws kms get-key-policy --key-id "$KEY" --policy-name default --query Policy --output text > "$POLICY"
  python3 - "$POLICY" <<'PY'
import json, sys
p = json.load(open(sys.argv[1]))
p["Statement"].append({"Sid": "EmulatorAccountDecrypt", "Effect": "Allow",
    "Principal": {"AWS": "arn:aws:iam::000000000000:root"},
    "Action": ["kms:Decrypt", "kms:DescribeKey", "kms:GenerateDataKey*"], "Resource": "*"})
json.dump(p, open(sys.argv[1], "w"))
PY
  aws kms put-key-policy --key-id "$KEY" --policy-name default --policy "file://$POLICY"
  agentcore deploy
)
```

The change lives in the emulator's memory, so it's gone after a restart, and you redo it after
the next bootstrap. Never apply it to a real account. Things that **didn't** help: running
`cdk bootstrap --bootstrap-kms-key-id AWS_MANAGED_KEY` (the bucket kept the CDK's key) and
re-uploading the code zip with `--sse AES256` (invoke still failed).

## Troubleshooting

| Error | Cause | Fix |
|---|---|---|
| `agentcore deploy`: `the AWS account could not be resolved in region 'us-east-1': self-signed certificate` | Node.js doesn't read `AWS_CA_BUNDLE`, so it doesn't trust the emulator's certificate | `export NODE_EXTRA_CA_CERTS=$HOME/.aws/emulator/9297/ca.pem`, or open a new terminal so the helper scripts set it |
| `agentcore deploy`: `S3 error: User: arn:aws:iam::000000000000:user/emulator is not authorized to perform: kms:Decrypt` | the emulator doesn't apply the CDK key policy's S3 condition | the [workaround above](#workaround-for-the-kmsdecrypt-error-on-deploy) |
| `agentcore invoke`: `No endpoint or agent found with qualifier 'DEFAULT'` | misleading: calling InvokeAgentRuntime directly shows `the agent runtime's code object at s3://... could not be read` | none on this build; a coverage gap. Run the agent with `agentcore dev` or on real AWS |
| `SSL: CERTIFICATE_VERIFY_FAILED` from the AWS CLI or Python | the shell isn't pointed at the emulator, or it restarted and wrote a new `ca.pem` | source the env file again, or open a new terminal |
| `AccessDenied` "Sign the request with the emulator credentials" | real AWS keys in the environment, or keys from an earlier run | source the env file again (it unsets real keys and points at this run's credentials) |

## Where emulated resources live

Everything you create — S3 buckets and objects, DynamoDB tables and items, SQS queues and
messages, Lambda functions — is held in the **emulator process's memory only**. Nothing is
written to a folder you can browse: there is no data directory on disk, and the bytes of a file
you upload exist only inside the running `aws-emulator` process.

The only files on disk are the per-run connection files in `~/.aws/emulator/9297/` (`config`,
`emulator_credentials`, `ca.pem`) and the log `~/.aws/emulator/9297.log` — these are how clients
connect, not your data, and they are rewritten on every start.

To see what exists, list it through the API while the emulator runs (`aws s3 ls`,
`aws dynamodb list-tables`, `aws sqs list-queues`, `aws lambda list-functions`). To keep data
across a restart, re-create it with a small seed script after each start; the emulator itself
does not persist.

## Process vs. shell, and stopping

Two separate things, often confused:

- **The emulator process** — one background `aws-emulator` process shared by all terminals. It
  has no idle timeout here, so it runs until you `kill` it, reboot, or it crashes. When it
  stops, **all emulated resources are wiped** (state is in memory only).
- **A shell's pointing** — the env vars in one terminal. `aws-emu-off` only unsets those vars in
  that shell; it does **not** stop the process, and other terminals stay connected.

So `aws-emu-off` does **not** stop the emulator — it only disconnects your current shell.

| Action | The process | Your shell |
|---|---|---|
| `aws-emu-off` | still running | → real AWS |
| open a new terminal (global on) | still running | auto-points at it again |
| `kill "$(pgrep -f 'aws-emulator -p 9297')"` | stopped, data wiped | vars still set but point at nothing |
| reboot | stopped | — |

### Stop the process

```bash
kill "$(pgrep -f 'aws-emulator -p 9297')"   # clean stop: deletes ~/.aws/emulator/9297/ and all state
```

With **global mode on**, opening a new terminal after this will start the emulator again
(`aws-emulator-global.sh` does that). To stop it and keep it stopped, also comment out the
`source ~/Desktop/courses/udemy-ai-fde/tools/aws-emulator-global.sh` line in `~/.bashrc`.

## Upgrade

Stop it, re-run the `apt-get install` command in step 1 (replaces the older version), check
`aws-emulator -v`, then start again. The restart clears state.

## Notes / limits

- Keep it on loopback (`127.0.0.1`); never disable TLS verification (`--no-verify-ssl`,
  `verify=False`, `NODE_TLS_REJECT_UNAUTHORIZED=0`).
- Never send production data or traffic to it.
- One Region per emulator; to test several Regions, run one emulator per Region on its own port.
- Not a security test target: it allows most requests signed with its own keys and doesn't
  evaluate policies like AWS, so don't use it to test IAM policies, KMS key policies, bucket
  policies or cross-account access.
