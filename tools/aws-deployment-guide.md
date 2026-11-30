# Deploying to AWS: a reference

The Week 3 labs put UnderCover on AWS in two different ways. Days 2 and 3 create every
resource with Python scripts (boto3), one call at a time. Days 4 and 5 deploy the agent with
the AgentCore CLI, which uses the AWS CDK to describe the infrastructure as code. This
document records both, so we can repeat them on another project: what each step does, the
order, the settings that matter, how to tear it all down, and when to choose which approach.

Part 1 is the scripted deployment from the W3D2 and W3D3 labs. Part 2 is the CDK: what it
is, how the course uses it, and how to use it on our own. Part 3 compares them.

## Contents

- [Before we start](#before-we-start)
- [Part 1: Deploying with boto3 (W3D2 and W3D3)](#part-1-deploying-with-boto3-w3d2-and-w3d3)
  - [What we deploy](#what-we-deploy)
  - [1. The app on Lambda](#1-the-app-on-lambda)
  - [2. The context layer on Lambda](#2-the-context-layer-on-lambda)
  - [3. The API key in AgentCore Identity](#3-the-api-key-in-agentcore-identity)
  - [4. The Gateway and its targets](#4-the-gateway-and-its-targets)
  - [5. The Policy](#5-the-policy)
  - [6. The Memory](#6-the-memory)
  - [7. Teardown](#7-teardown)
  - [Gotchas](#gotchas)
- [Part 2: The AWS CDK](#part-2-the-aws-cdk)
  - [What it is](#what-it-is)
  - [How the course uses it](#how-the-course-uses-it)
  - [Using the CDK on our own](#using-the-cdk-on-our-own)
  - [Removing it](#removing-it)
- [Part 3: Which approach, when](#part-3-which-approach-when)

## Before we start

Everything here assumes the Day 1 setup: an AWS account with MFA on root, the region
`us-east-1`, a monthly budget with alerts, and an IAM user (`undercover` in the course) whose
access key `aws configure` saved. Scripts and the CLI use that user, never root. At a client
we ask their IT team for an IAM user or role with the permissions the work needs.

Three habits run through every lab, and we keep them on any project:

- We name everything with a project prefix (`undercover-...`) and tag it
  (`project=undercover`), so the teardown can find each resource by name instead of from a
  list we hoped to keep up to date.
- We make every step safe to run twice: create the resource if it's missing, update it in
  place if it exists. A deployment that stops halfway can then just be run again.
- We watch spend with `uv run monitor.py`, and we run the teardown at the end of a session.
  AWS has no hard spending cap.

To try boto3 code with no account and no cost, the local AWS emulator in
[`aws-emulator-setup.md`](aws-emulator-setup.md) answers the same API calls. It covers the
common services (STS, S3, Lambda, IAM, DynamoDB, SQS), but not necessarily AgentCore, so the
Gateway, Policy, Identity and Memory steps need a real account.

## Part 1: Deploying with boto3 (W3D2 and W3D3)

### What we deploy

By the end of Day 3, the claim agent (still on the laptop) reaches everything through one
AgentCore Gateway:

```mermaid
flowchart LR
  agent["Claim agent<br/>on the laptop"] -->|SigV4-signed MCP| gw["AgentCore Gateway"]
  gw --> pol{"Policy<br/>Cedar rules"}
  pol -->|X-API-Key from Identity| app["App on Lambda<br/>public Function URL"]
  pol -->|signed with the Gateway's role| ctx["Context layer on Lambda<br/>IAM-auth Function URL"]
  app --> db[("Supabase")]
  agent -.-> mem[("AgentCore Memory")]
```

The pieces, and the order we create them in, since each one needs the one before:

| Step | Resource | Day | Why it's needed |
|---|---|---|---|
| 1 | the app on Lambda, with a Function URL | 2 | the backend and dashboard at a public address |
| 2 | the context layer on Lambda, with an IAM-auth Function URL | 3 | the business's definitions and rules as MCP tools |
| 3 | an API key credential provider in AgentCore Identity | 2 | so the Gateway, not the agent, holds the app's key |
| 4 | the Gateway, its role and its targets | 2, 3 | one list of tools for the agent |
| 5 | a policy engine and Cedar policies | 2 | a rule check on every tool call |
| 6 | an AgentCore Memory | 3 | the agent's notes on each customer |

### 1. The app on Lambda

Lambda runs our code from a zip file, on Linux, one request at a time per copy.

1. Build the package. We build the dashboard (`npm run build`), export the server's
   dependency group at the exact locked versions and install the Linux wheels into a folder,
   then add our own code:

   ```bash
   uv export --only-group server --no-hashes --no-emit-project --output-file build/requirements.txt
   uv pip install --target build/lambda --python-platform x86_64-manylinux2014 \
     --python-version 3.12 --only-binary :all: -r build/requirements.txt
   ```

   Then we copy `src/undercover/backend/` (without tests), `data/` and the dashboard's
   `dist/` into the folder and zip it. A zip uploaded directly must stay under Lambda's 50 MB
   limit.

2. Create the log group ourselves with a retention period (7 days in the labs). If we let
   Lambda create it, it keeps logs forever.

3. Create the function's role. It trusts `lambda.amazonaws.com` and may only write to that
   log group. This is least privilege from the start: the function can do nothing else in the
   account.

4. Create the function, or update it in place if it exists. The settings that matter:

   ```python
   settings = {
       "Runtime": "python3.12",
       "Handler": "backend.main.handler",          # Mangum wraps the FastAPI app
       "Timeout": 30,
       "MemorySize": 1024,
       "Environment": {"Variables": {
           "DATABASE_URL": database_url.replace(":5432/", ":6543/"),   # transaction pooler
           "VITE_SUPABASE_URL": supabase_url,
           "UNDERCOVER_API_KEY": api_key,
       }},
   }
   ```

   Lambda starts a copy of the function for each concurrent request, so the backend opens one
   database connection per request through Supabase's transaction pooler on port 6543. Pooled
   connections from many copies would quickly use up the free session pooler's 15.

5. Give it a Function URL, a free public HTTPS address, with `AuthType="NONE"`. It needs two
   resource permissions, `lambda:InvokeFunctionUrl` and `lambda:InvokeFunction` for any
   principal, or every request gets a 403. Because anyone can reach the URL, the app itself
   must check the API key on the agent's routes and the handlers' sign-in on everything else.

6. Try it. The first request after a while idle takes a few seconds (a cold start).

### 2. The context layer on Lambda

The context layer is a second function, built and deployed the same way, with three
differences:

- Its package holds the `context` dependency group and the `context/` folder: the MCP server
  and its seven files. It needs no environment variables, since everything it serves is in
  the package.
- Its handler is `context.server.handler`, with 512 MB of memory.
- Its Function URL uses `AuthType="AWS_IAM"`, so a request must be signed with AWS
  credentials allowed to invoke it. The Gateway will be allowed; the public is refused.

### 3. The API key in AgentCore Identity

The app's API key goes into AgentCore Identity as an API key credential provider, which
stores it in AWS Secrets Manager. The Gateway fetches it and adds it to each call to the app,
so the agent never holds the key. Running the step again updates the key.

### 4. The Gateway and its targets

1. The Gateway's role. It trusts AgentCore and is usable only by gateways with our name in
   our account. To fetch the key it needs three permissions: the workload access token, the
   API key from the token vault, and the secret in Secrets Manager. On Day 3 it also gets
   `lambda:InvokeFunctionUrl` and `lambda:InvokeFunction` on the context layer's function.

2. The Gateway, created with:

   ```python
   agentcore.create_gateway(
       name=GATEWAY_NAME, roleArn=gateway_role["Arn"],
       protocolType="MCP",           # it speaks MCP to the agent
       authorizerType="AWS_IAM",     # callers sign requests with their AWS credentials
       exceptionLevel="DEBUG",       # errors say what went wrong; drop it in production
       tags=PROJECT_TAG,
   )
   ```

3. The targets. Each target becomes a set of tools named `<target>___<operation>`.

   | Target | Configuration | How the Gateway authenticates to it |
   |---|---|---|
   | the app (`undercover-app`) | an OpenAPI document, inline: the app's agent-only API, with exactly the operations the agent may use | the API key, in the `X-API-Key` header |
   | the context layer (`undercover-context`) | an MCP server: `{"mcpServer": {"endpoint": f"{context_url}/mcp"}}` | the Gateway's own IAM role, signing for the `lambda` service |

   The OpenAPI document is the security boundary: an operation that isn't in it can't be
   called through the Gateway. FastAPI doesn't put the app's address in the document, so we
   add it before creating the target.

4. Calling it. The agent uses an MCP client over streamable HTTP, with an `httpx.Auth` that
   signs each request with SigV4 for the `bedrock-agentcore` service. An error from the app
   comes back as the tool's result; a refusal by the Gateway itself is an MCP error.

### 5. The Policy

1. Create a policy engine, and give the Gateway's role permission to use it.
2. Attach it to the Gateway in `LOG_ONLY` mode first. `update_gateway` needs every setting
   sent again, not only the new one.
3. Add the policies. Once an engine is attached, every call is refused unless a policy
   permits it, so the first policy permits all the target's tools. A `forbid` always wins over
   a `permit`:

   ```cedar
   forbid(
     principal is AgentCore::IamEntity,
     action == AgentCore::Action::"undercover-app___pay_claim",
     resource == AgentCore::Gateway::"<gateway arn>"
   )
   when { context.input.amount.greaterThan(decimal("1000.00")) };
   ```

   The amount arrives as a JSON number, which Cedar reads as a `decimal`, so the comparison is
   `greaterThan`, not `>`.

4. In log-only mode, check what the engine would refuse, using its decision metrics in
   CloudWatch (a minute or two behind). Then switch to `ENFORCE`.

### 6. The Memory

```python
agentcore.create_memory(
    name=MEMORY_NAME,
    eventExpiryDuration=7,     # days; the shortest allowed
    memoryStrategies=[
        {"semanticMemoryStrategy": {"name": "customer_facts",
                                    "namespaceTemplates": ["/customers/{actorId}/facts/"]}},
        {"summaryMemoryStrategy": {"name": "claim_summaries",
                                   "namespaceTemplates": ["/customers/{actorId}/claims/{sessionId}/"]}},
    ],
    tags=PROJECT_TAG,
)
```

Creating it takes about two and a half minutes; we poll `get_memory` until it leaves
`CREATING`. Each event belongs to an actor (the customer) and a session (the claim), and
extraction into memory records runs in the background, about a minute and a half later.

### 7. Teardown

We delete in dependency order, finding each resource by name:

1. Gateway targets, then the Gateway (wait until its targets are gone).
2. Policies, then the policy engine.
3. The API key credential provider. AgentCore deletes its secret a few seconds later.
4. The Memory.
5. The roles we made for the Gateway: first their inline policies, then the role.
6. If we're done with the course or project: each function, then its role, then its log
   group. Deleting a function also deletes its URL. (The labs keep the functions between days,
   since they cost nothing idle.)

Afterwards we check the cost with `uv run monitor.py`, and on the final day the course also
checks AWS Resource Explorer for anything left.

### Gotchas

- IAM is eventually consistent. A new role or permission can take seconds, or up to a minute
  for AgentCore, to be usable, so every create step retries on errors like "Failed to obtain
  execution role credentials" or Lambda's `InvalidParameterValueException`.
- A public Function URL needs both resource permissions, or every request is a 403.
- Lambda's file system is read-only except `/tmp`, and the backend must import nothing from
  outside the package. The Lambda handler runs with no startup hook (`lifespan="off"`), so it
  must not rely on one (for example, to seed the database).
- Prepared statements are off on the transaction pooler (`prepare_threshold=None`).
- `update_gateway` replaces the whole configuration; send every setting each time.

## Part 2: The AWS CDK

### What it is

The AWS Cloud Development Kit (CDK) is infrastructure as code. Instead of calling the API
step by step, we write a program, in TypeScript or Python among others, that declares the
resources we want. The CDK turns that program into a CloudFormation template, and
CloudFormation creates, updates and deletes the resources as one unit, called a stack.

The words we need:

| Term | What it is |
|---|---|
| App | the CDK program; it defines one or more stacks |
| Stack | one deployable unit, which becomes one CloudFormation stack |
| Construct | a building block inside a stack: a single resource, or a ready-made pattern of several |
| Synth (`cdk synth`) | runs the program and writes the CloudFormation template, without deploying |
| Deploy (`cdk deploy`) | uploads the code and template, and has CloudFormation apply the changes |
| Diff (`cdk diff`) | shows what a deploy would change in the account |
| Bootstrap (`cdk bootstrap`) | a one-time stack per account and region, `CDKToolkit`, that the CDK deploys through |

What we gain over the scripted approach: CloudFormation tracks the state, so a deploy only
changes what differs, a failed deploy rolls back, and deleting the stack deletes what it
made. Dependencies between resources are worked out for us, and the retries for eventual
consistency are CloudFormation's problem, not ours.

### How the course uses it

In Week 3 Days 4 and 5, the agent runs on AgentCore Runtime. We don't write CDK code
directly: the AgentCore CLI does.

- `agentcore/agentcore.json` declares what the project deploys: one runtime (`agent`, built
  as a zip from `runtime/`, Python 3.12, a session ends after 60 idle seconds), and three
  credentials for AgentCore Identity. It's the file we edit.
- `agentcore/cdk/` is a small CDK app (TypeScript). `bin/cdk.ts` reads `agentcore.json` and
  creates one stack per target. `lib/cdk-stack.ts` builds it with the `AgentCoreApplication`
  construct from `@aws/agentcore-cdk`, and adds three things the CLI can't set yet: it stages
  the code (copies `runtime/` and the agent, and writes a `pyproject.toml` from the `runtime`
  dependency group at locked versions), puts the runtime on platform version V2 (each session
  starts from a snapshot taken after import), and passes non-secret settings from
  `agentcore/.env.local` as environment variables.
- The commands:

  ```bash
  npm ci --prefix agentcore/cdk     # once, the CDK app's packages
  agentcore dev                     # run the agent locally
  agentcore deploy                  # synth + deploy (about 7 minutes, mostly the snapshot)
  agentcore status                  # what the project has deployed
  agentcore invoke --runtime agent  # call it
  agentcore remove all --yes        # take everything out of the configuration...
  agentcore deploy --yes            # ...and this deploy deletes it from AWS
  ```

The first deploy in an account creates the bootstrap stack `CDKToolkit`: an S3 bucket for
the code, a KMS key for the bucket at $1 a month, and five IAM roles. One of them is the
role CloudFormation deploys with, and it has administrator access in the account. That is
the CDK's default, and the largest change the course makes to an account, so we remove it
when we're done (below). Each project deploy then creates a stack named
`AgentCore-<project>-default` with the runtime and its role.

### Using the CDK on our own

When we need infrastructure the AgentCore CLI doesn't cover, we write a CDK app ourselves:

```bash
npm install -g aws-cdk                     # the CDK CLI
mkdir infra && cd infra
cdk init app --language typescript         # or --language python
cdk bootstrap                              # once per account and region
cdk synth                                  # check the template
cdk diff                                   # see what would change
cdk deploy                                 # apply it
cdk destroy                                # delete the stack
```

As a sketch of the same app function as Part 1, step 1, in CDK (the package folder is the
one Part 1 builds):

```typescript
import { Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import { Construct } from 'constructs';

export class AppStack extends Stack {
  constructor(scope: Construct, id: string, props?: StackProps) {
    super(scope, id, props);

    const logGroup = new logs.LogGroup(this, 'AppLogs', {
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const app = new lambda.Function(this, 'App', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'backend.main.handler',
      code: lambda.Code.fromAsset('../build/lambda'),
      timeout: Duration.seconds(30),
      memorySize: 1024,
      logGroup,
      environment: {
        DATABASE_URL: process.env.DATABASE_URL ?? '',
        VITE_SUPABASE_URL: process.env.VITE_SUPABASE_URL ?? '',
      },
    });

    app.addFunctionUrl({ authType: lambda.FunctionUrlAuthType.NONE });
    Tags.of(this).add('project', 'undercover');
  }
}
```

The CDK creates the function's role with permission to write logs, and adds the Function
URL's permissions for us: the steps Part 1 does by hand. Two things to watch: secrets such as
the API key belong in Secrets Manager or AgentCore Identity, read at run time, not in an
environment variable written into the template; and resources that hold data default to
being kept when the stack is deleted, unless we set a removal policy.

AgentCore resources (Gateway, Policy, Memory) also have CloudFormation resource types, so
they can live in the same CDK app. In the course they're created with boto3 instead, because
the labs teach each piece one step at a time.

### Removing it

`cdk destroy` (or `agentcore remove all` followed by `agentcore deploy`) deletes a project's
stack. The bootstrap stays, because every CDK deploy in the account and region uses it. To
remove it as well, the course first checks that no other stack still deploys through it, then
empties its bucket, deletes the `CDKToolkit` stack and then the bucket. Deleting the stack
schedules the KMS key for deletion, and its $1 a month stops. The next deploy creates the
bootstrap again.

## Part 3: Which approach, when

| | boto3 scripts (W3D2, W3D3) | CDK (W3D4, W3D5) | The console |
|---|---|---|---|
| Good for | learning each resource; one-off setup; quick experiments; things CloudFormation doesn't support yet | anything that will be deployed more than once or by more than one person; production; several environments | exploring and checking, never as the record of what exists |
| State | none; we find resources by name and make each step safe to rerun | CloudFormation tracks it | none |
| Change safety | we write the update and retry logic ourselves | `cdk diff` before, rollback on failure | none |
| Teardown | a script, in dependency order, by name | `cdk destroy` deletes the stack | by hand |
| Review | read the script | read the code and the `cdk diff` in a pull request | not reviewable |
| Costs and footprint | only what we create | the bootstrap stack: a bucket, a $1/month key, and an admin deploy role | only what we create |

Our default: we use scripts while we're learning a service or trying an idea, and move to the
CDK as soon as the infrastructure is something we'll deploy again, hand over, or run in more
than one environment. At a client, we also follow what their platform team already uses
(CDK, Terraform or CloudFormation), since they'll own it after handover.

## Sources

- Labs: `labs/week3day2_lab2.ipynb` (the app on Lambda, the Gateway, the Policy),
  `labs/week3day3.ipynb` (the context layer, two targets, the Memory),
  `labs/week3day4_lab1.ipynb` and `labs/week3day4_lab2.ipynb` (the AgentCore CLI and the
  CDK bootstrap), `labs/week3day5_lab2.ipynb` (the final teardown).
- The CDK app: `setup/setup_week3day4/agentcore/` (`agentcore.json`, `cdk/bin/cdk.ts`,
  `cdk/lib/cdk-stack.ts`).
- Notes: [W3D2](../docs/notes/summary-and-examples/week-3/W3D2-security-guardrails-api-gateways.md),
  [W3D3](../docs/notes/summary-and-examples/week-3/W3D3-context-layer-and-integrations.md),
  [W3D4](../docs/notes/summary-and-examples/week-3/W3D4-production-deployment.md).
