"""Host-independent job producer primitives; no orchestration or history."""
from . import exchange
from .models import JobEvent, JobOutput, JobSnapshot
from .process import ProcessObservation, observe_pid
from .registry import JobReader, JobRegistry, Subscription, STATES, TERMINAL
from .streams import ProcessStreamCapture

PRODUCER_PROTOCOL_VERSION = 1

__all__ = ["exchange", "JobEvent", "JobOutput", "JobSnapshot", "ProcessObservation",
           "observe_pid", "JobReader", "JobRegistry", "Subscription", "STATES",
           "TERMINAL", "ProcessStreamCapture", "PRODUCER_PROTOCOL_VERSION"]
