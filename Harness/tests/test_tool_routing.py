import unittest
from harness.tool_routing import choose_tool, ToolRoute


class ToolRoutingTests(unittest.TestCase):
    def route(self, **patch):
        return choose_tool(**dict(dict(requested='auto', policy_allowed=True,
                                      native='eligible', mcp='eligible'), **patch))

    def test_native_preferred(self):
        self.assertEqual(self.route(), ToolRoute('native', 'NATIVE_PREFERRED'))

    def test_optional_mcp(self):
        self.assertEqual(self.route(native='unavailable').backend, 'mcp')

    def test_mcp_absent_preserves_native(self):
        self.assertEqual(self.route(mcp='unavailable').backend, 'native')

    def test_denied_or_unknown_native_not_bypassed(self):
        for state in ('denied', 'unknown'):
            self.assertEqual(self.route(native=state).backend, 'none')

    def test_no_eligible_mcp(self):
        for state in ('denied', 'unknown', 'unavailable'):
            self.assertEqual(self.route(native='unavailable', mcp=state).backend, 'none')

    def test_explicit_selection_no_fallback(self):
        self.assertEqual(self.route(requested='mcp').backend, 'mcp')
        self.assertEqual(self.route(requested='mcp', mcp='unavailable').backend, 'none')
        self.assertEqual(self.route(requested='native', native='unavailable').backend, 'none')

    def test_explicit_route_requires_independent_eligibility_and_policy(self):
        for state in ('denied', 'unknown'):
            self.assertEqual(self.route(requested='mcp', native=state).backend, 'mcp')
            self.assertEqual(self.route(requested='mcp', native=state, policy_allowed=False).backend, 'none')
            self.assertEqual(self.route(requested='mcp', native=state, mcp='unknown').backend, 'none')

    def test_policy_denial(self):
        for requested in ('auto', 'native', 'mcp'):
            self.assertEqual(self.route(requested=requested, policy_allowed=False).reason, 'POLICY_DENIED')

    def test_malformed_input(self):
        for patch in (dict(policy_allowed=1), dict(native=True), dict(mcp=[]), dict(requested='codex')):
            self.assertEqual(self.route(**patch).reason, 'INVALID_CAPABILITY')
