"""Definitive rejection is distinct from an ambiguous issue-creation response."""
class IssueCreationRejected(ValueError):
    def __init__(self,message,http_status=None):
        super().__init__(message)
        self.http_status=http_status
