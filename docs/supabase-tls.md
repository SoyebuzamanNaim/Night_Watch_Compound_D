# Supabase TLS trust anchor

The production Session pooler uses port5432 and hostname-verified TLS (`sslmode=verify-full`). The public CA certificate in `app/supabase-root-ca.pem` comes from Supabase's official download URL:

https://supabase-downloads.s3-ap-southeast-1.amazonaws.com/prod/ssl/prod-ca-2021.crt

SHA256: `700723581420dd1ac98fd7e9ac529f0ef210eadcaf87fc868a3ad7d114c2f3b7`.

This is a public trust certificate, not a private key or application credential. The local ignored database URL points to the local certificate. Deployment substitutes `sslrootcert=app/supabase-root-ca.pem` in memory before sending DATABASE_URL securely to Render, so a developer-machine absolute path is never used in production. Database passwords and API keys remain only in ignored local env files and the Render environment. TLS verification is never disabled.
