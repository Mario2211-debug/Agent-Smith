"""Legacy single-provider clients used by agent_mbpp.py."""

# End the answer after its code block: otherwise some models keep writing
# invented observations and spend the whole output token budget.
STOP_SEQUENCES = ["<end_code>", "\nObservation:"]
