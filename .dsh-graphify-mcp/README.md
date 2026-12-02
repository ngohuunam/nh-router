# Graphify MCP

Configuration-only DSH bundle for https://api.graphify.com/mcp, named `graphify`.

DSH 0.2.2-rc.5 has no native MCP OAuth flow. This bundle uses the supported stdio client with `mcp-remote@0.17.2 --transport http-only` to provide OAuth and remote Streamable HTTP. Browser consent is required. Tokens are managed by mcp-remote in its local user credential cache and are not stored in this bundle.

Install this directory with DSH Plugins > Add plugin or the plugin_manager install_bundle tool. New installation supports live activation. Keep this directory because local installation links it. Disable/remove @local/graphify-mcp through Plugins to disconnect it. Other MCP entries are preserved.

After sign-in, select Graphify workspace `huu-s-workspace` before querying repositories. Connection success must be verified by an actual Graphify tool call.
