"""grant-regime-change-detector: offline grant regime classification."""
from .grant_regime import PeriodSnapshot, VERDICTS, detect

__all__ = ["PeriodSnapshot", "VERDICTS", "detect"]
