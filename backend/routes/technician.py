"""Technician views reuse permission-scoped ticket and dashboard controllers.

The shared controllers always check current assignment, including on POST and
attachment access. No parallel implementation can bypass those checks.
"""
