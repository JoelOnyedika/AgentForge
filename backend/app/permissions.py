"""Single place that decides which role may do what."""
ALL = {"owner", "admin", "developer", "viewer"}
BUILDERS = {"owner", "admin", "developer"}
MANAGERS = {"owner", "admin"}

POLICY = {
    "org.read": ALL,
    "member.invite": MANAGERS,
    "audit.read": MANAGERS,
    "agent.read": ALL,
    "agent.write": BUILDERS,
    "agent.run": BUILDERS,
    "provider.write": MANAGERS,
    "key.manage": MANAGERS,
    "mcp.manage": MANAGERS,
}
