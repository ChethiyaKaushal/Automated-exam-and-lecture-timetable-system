"""Settings read from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    solver_time_limit_seconds: float
    gemini_api_key: str
    gemini_model: str
    # Gurobi WLS licence. All three set -> used by create_env(); otherwise gurobi.lic is used.
    gurobi_wls_access_id: str = ""
    gurobi_wls_secret: str = ""
    gurobi_license_id: str = ""

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def gurobi_wls_configured(self) -> bool:
        return bool(self.gurobi_wls_access_id and self.gurobi_wls_secret and self.gurobi_license_id)


def load_settings() -> Settings:
    return Settings(
        solver_time_limit_seconds=float(os.environ.get("SOLVER_TIME_LIMIT_SECONDS", "120")),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-3.6-flash").strip(),
        gurobi_wls_access_id=os.environ.get("GUROBI_WLS_ACCESS_ID", "").strip(),
        gurobi_wls_secret=os.environ.get("GUROBI_WLS_SECRET", "").strip(),
        gurobi_license_id=os.environ.get("GUROBI_LICENSE_ID", "").strip(),
    )