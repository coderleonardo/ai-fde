"""Deploy on a workspace tier that requires Lakebase scale-to-zero.

On this workspace, `agentbricks deploy` fails with "Scale-to-zero must be enabled for this workspace
tier." because the managed Runtime Store API (`/api/2.0/agents/runtime-stores`) creates its compute
without scale-to-zero and offers no option to change that. The CLI still ships a legacy backend that
creates (or reuses) a plain Lakebase project, `agent-bricks-<deployment>-runtime-store`; Lakebase
gives that project's compute scale-to-zero by default (24 h idle timeout), so the workspace accepts
it. This script switches the CLI to the legacy backend and runs `agentbricks deploy`:

    ~/.local/share/uv/tools/databricks-agentbricks/bin/python scripts/deploy_scale_to_zero.py my-agent-test

Arguments after the script name are passed to `agentbricks deploy`. Relies on the private
`_USE_MANAGED_RUNTIME_STORE` switch in databricks-agentbricks 0.11.0; recheck after upgrading.
Memory and session stores hit the same limit, so leave them unbound on this workspace.
"""

import sys

import databricks_agentbricks.cli.deploy as deploy_cli
import databricks_agentbricks.services.deployment.config as deploy_config

deploy_config._USE_MANAGED_RUNTIME_STORE = False
deploy_cli._USE_MANAGED_RUNTIME_STORE = False

from databricks_agentbricks.cli import main  # noqa: E402

sys.argv = ["agentbricks", "deploy", *sys.argv[1:]]
sys.exit(main())
