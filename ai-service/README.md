# AI scheduling service

## Gurobi solver

- **Default solver: Gurobi.** CP-SAT can be chosen per request with `options.solver = "cp-sat"`.
  There is no automatic fallback: if Gurobi cannot run, the response is `MODEL_INVALID` with a reason.
- **Install:** `pip install -r requirements.txt` (includes `gurobipy`).
- **Licence:** a free academic WLS licence from the Gurobi portal.
  - Generate it on the university network. It is valid for 90 days; extend it before it expires.
  - It allows 2 concurrent sessions.
  - Put `gurobi.lic` in `C:\gurobi\` (or your home folder), or set `GUROBI_WLS_ACCESS_ID`,
    `GUROBI_WLS_SECRET` and `GUROBI_LICENSE_ID`.
  - Never commit the licence.
- **Without a licence** `gurobipy` only solves small models. The tests still pass: their inputs are small,
  and tests that are not about Gurobi do not need it.
- **Behind a proxy at home:** run `$env:NO_PROXY="*"` before starting the service or the tests.
