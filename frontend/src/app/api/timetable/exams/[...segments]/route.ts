import { proxyExams } from "@/services/server/timetableProxy";

type Context = { params: Promise<{ segments: string[] }> };
const positiveId = (value: string) => /^[1-9][0-9]*$/.test(value);
const solvers = ["gurobi", "cp-sat"];

export async function GET(request: Request, { params }: Context) {
  const { segments } = await params;
  const [periodId, section, draftId] = segments;
  if ((segments.length === 1 && (periodId === "periods" || positiveId(periodId)))
    || (segments.length === 3 && positiveId(periodId)
      && (section === "drafts" || section === "solver-drafts") && positiveId(draftId))) {
    return proxyExams(segments.join("/"), request);
  }
  return Response.json({ message: "Exam timetable page not found." }, { status: 404 });
}

export async function POST(request: Request, { params }: Context) {
  const { segments } = await params;
  const [periodId, action, solverAction] = segments;
  // Publish a saved draft: {periodId}/drafts/{timetableId}/publish
  if (segments.length === 4 && positiveId(periodId) && action === "drafts" && positiveId(solverAction)
      && segments[3] === "publish") {
    return proxyExams(segments.join("/"), request);
  }
  if (segments.length === 3 && positiveId(periodId) && action === "solver-drafts" && solverAction === "generate") {
    const solver = new URL(request.url).searchParams.get("solver") ?? "gurobi";
    if (!solvers.includes(solver)) {
      return Response.json({ message: "Choose Gurobi or CP-SAT to generate a timetable." }, { status: 400 });
    }
    return proxyExams(`${periodId}/solver-drafts/generate?solver=${solver}`, request, true);
  }
  if (segments.length !== 2 || !positiveId(periodId) || !["preview", "review", "drafts"].includes(action)) {
    return Response.json({ message: "Exam timetable action not found." }, { status: 404 });
  }
  if (action === "preview") {
    const engine = new URL(request.url).searchParams.get("engine") ?? "java";
    if (engine !== "java" && engine !== "gemini") {
      return Response.json({ message: "Choose Java or Gemini to generate a timetable." }, { status: 400 });
    }
    return proxyExams(`${periodId}/preview?engine=${engine}`, request, engine === "gemini");
  }
  return proxyExams(segments.join("/"), request);
}
