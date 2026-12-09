/* AWS wiring for the gate. Env (none of it secret):
     ALLOWED_ORIGINS    comma list of website addresses
     SUPABASE_JWKS_URL  https://<ref>.supabase.co/auth/v1/.well-known/jwks.json
     SUPABASE_JWT_ISS   https://<ref>.supabase.co/auth/v1
     RUNNER_FUNCTION    name or ARN of the runner Lambda */

import { InvokeCommand, LambdaClient } from '@aws-sdk/client-lambda';
import { createRemoteJWKSet, jwtVerify } from 'jose';
import { makeGate, parseOrigins, type RunnerReply } from './gate.js';

const need = (k: string): string => {
  const v = process.env[k];
  if (!v) throw new Error(`missing env ${k}`);
  return v;
};

const jwks = createRemoteJWKSet(new URL(need('SUPABASE_JWKS_URL')));
const issuer = need('SUPABASE_JWT_ISS');
const runner = need('RUNNER_FUNCTION');
const lambda = new LambdaClient({});

export const handler = makeGate({
  allowedOrigins: parseOrigins(need('ALLOWED_ORIGINS')),
  async verify(token) {
    const { payload } = await jwtVerify(token, jwks, { issuer, audience: 'authenticated' });
    if (!payload.sub) throw new Error('no sub');
    return payload.sub;
  },
  async invokeRunner(job): Promise<RunnerReply> {
    const out = await lambda.send(
      new InvokeCommand({ FunctionName: runner, Payload: Buffer.from(JSON.stringify(job)) }),
    );
    if (out.FunctionError || !out.Payload) throw new Error('runner error');
    return JSON.parse(Buffer.from(out.Payload).toString('utf8')) as RunnerReply;
  },
  log: (entry) => console.log(JSON.stringify(entry)),
});
