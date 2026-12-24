// The Worker of kestrel-autonomy.com: people flying together (beam.ts), and accounts for the rest of /api/.
import accounts, { type Env as AccountsEnv } from "./accounts.ts";
import { enterBeam, type Env as BeamEnv } from "./beam.ts";
export { BeamServers } from "./beam.ts";

export default {
  fetch: (request: Request, env: AccountsEnv & BeamEnv) => (new URL(request.url).pathname === "/api/beam" ? enterBeam(request, env) : accounts.fetch(request, env)),
};
