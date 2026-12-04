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

### Two-stage solve

1. **Stage 1, timetable:** all exam rules (H1–H9, S-a > S-d > S-b > S-e > S-c) and the total capacity per
   timeslot, without choosing venues. It gets most of the time limit.
2. **Stage 2, venues:** one small venue model per session, in time order, with the starts fixed. Hard
   venue rules: every student seated, venue capacity per slot, unavailable venues, fixed venues, V-4.
   Soft venue rules, highest weight first:
   - **P3:** a reserve venue (priority 3 or worse) is used only when the others cannot seat the session.
   - **A:** an exam part with more than 25 students has its venue to itself (versions of one shared exam may share).
   - **R4:** at most one venue of an exam part is not full; a student group is not split over venues.
   - **B:** when an exam uses several venues, the better one is filled first, so the leftover is in the last one.
   - **R5:** versions of one shared exam sit in the venues of the largest version.
   - **R6:** an exam (or a leftover piece) of 25 students or fewer does not open a venue for itself alone.
   - **R7:** a batch (student group) keeps its venues over the exam period.
   - **R3:** fewest empty seats.
   - **R1/R2:** big exams get the venues with the best priority.

   The venues of each exam are listed in fill order: best venue first, leftover venue last.

`options.solver = "cp-sat"` uses the older single-model CP-SAT solver with its own venue soft rules
(VS-1..VS-5), so its venue allocations differ from Gurobi's.
