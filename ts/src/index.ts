import { main } from "./server.js";

main().catch((err: unknown) => {
  console.error(err instanceof Error ? err.message : "server failed to start");
  process.exit(1);
});
