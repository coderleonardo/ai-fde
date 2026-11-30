"""The refusals the claim agent's model sees: an answer of no, with its reason."""


class Refusal(Exception):
    """A system refused what the agent asked, and said why.

    The graph gives the model the reason, so the claim's work goes on.
    """


class ToolRefused(Refusal):
    """An MCP tool answered with an error: the app's or the context layer's no."""


class GatewayRefused(Refusal):
    """The AgentCore Gateway refused the call itself, before it reached the target."""
