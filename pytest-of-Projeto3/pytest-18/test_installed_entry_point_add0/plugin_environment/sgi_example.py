from sgi.capabilities import CapabilitySpec
def execute(ctx):
    assert ctx.native is None
    return {"data": {"verified": True}}
def register(registry):
    registry.register(CapabilitySpec(key="example.external", output="external_report"), execute)
