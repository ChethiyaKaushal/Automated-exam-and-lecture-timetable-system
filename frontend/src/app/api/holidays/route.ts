
import { proxyHolidays } from "@/services/server/timetableProxy";

export async function GET(request: Request) {
  return proxyHolidays(request);
}
