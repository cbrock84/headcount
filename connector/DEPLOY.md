# Putting the connector online

The connector runs as the Cloudflare Worker `headcount-mcp` at `https://mcp.chrisbrockllc.com/mcp`,
in the Chris Brock LLC account, which also holds the `chrisbrockllc.com` zone. `wrangler.toml` names
that address as a custom domain, so a deploy creates its DNS record. No workers.dev address.

## Deploying

Start the `connector-deploy` workflow by hand from the Actions tab on `main` and type `deploy`.
It checks the build, runs the tests, deploys, waits for the address to answer, and runs
`tests/smoke.mjs` against it. It needs, in the repository settings:

- Secret `CLOUDFLARE_API_TOKEN`: a token limited to the Chris Brock LLC account with
  Workers Scripts: Edit, plus Zone: Workers Routes: Edit and DNS: Edit on `chrisbrockllc.com`.
- Variable `CLOUDFLARE_ACCOUNT_ID`: `860ca208a567958b70703647fb8d2189`.
- Variable `OPENAI_APPS_CHALLENGE` (optional): the domain check token, below.

The first deploy was made through the Cloudflare API on 2026-12-31 (D59); the workflow is for later
deploys once the token exists.

## OpenAI's domain check

The plugin portal gives a token and fetches it from
`https://mcp.chrisbrockllc.com/.well-known/openai-apps-challenge`. The Worker serves the value of
its `OPENAI_APPS_CHALLENGE` variable there as plain text, and a 404 while it is unset. Set the
repository variable and run the workflow, or set the Worker variable in the Cloudflare dashboard
(Workers, headcount-mcp, Settings, Variables). A later workflow deploy replaces dashboard variables,
so keep the repository variable in step once it exists.

## Logs and privacy

`wrangler.toml` keeps Workers Logs and traces off, and the code logs nothing, to match the plugin
privacy notice. Cloudflare still sees each request's IP address and headers to deliver and protect
traffic, under its own policy, and shows aggregate request counts in the dashboard.
