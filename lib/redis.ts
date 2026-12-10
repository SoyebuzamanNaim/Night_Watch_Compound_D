import { Redis } from '@upstash/redis';

// Optional SDK client requested separately; the Python bank engine keeps Redis disabled.
export const redis = Redis.fromEnv({
  retry: false,
  signal: () => AbortSignal.timeout(1000),
});
