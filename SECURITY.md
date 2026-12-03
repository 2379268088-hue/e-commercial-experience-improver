# Security Policy

## Safety Architecture

`E-commercial experience improver` inspects public e-commerce storefronts. To protect both operators and target merchants, the service enforces strict runtime boundaries:

- **SSRF & DNS Rebinding Defense**: Every outbound request validates scheme (`http` / `https`), port (`80` / `443`), and all resolved DNS records before connecting. Private, loopback, link-local, multicast, and reserved IP ranges (including IPv6 transition prefixes) are rejected, and each hop connects directly to the verified IP while preserving TLS SNI.
- **Polite Read-Only Transport**: Outbound probes only issue `GET` requests, honor `robots.txt` per simulated agent profile, cap single responses at `2 MB` (`24 MiB` total per audit), and pace requests at a minimum `0.5s` interval per origin.
- **Indirect Prompt Injection (IPI) Sanitization**: Hidden DOM text (`display:none`, `visibility:hidden`, zero-opacity nodes, HTML comments, scripts) and prompt-override patterns are stripped and logged before any optional LLM analysis.
- **Spreadsheet Formula Escaping**: Exported `.csv` files prefix cells starting with `=`, `+`, `-`, `@`, tab, or newline characters with `'` to prevent spreadsheet formula execution.
- **Authenticated Webhooks**: `/api/v1/webhooks/shopify/products-update` verifies raw request bodies using constant-time `HMAC-SHA256` comparison and binds tenant domains locally rather than trusting unverified headers.

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.0.x` | Yes |

## Reporting a Vulnerability

Please open a security advisory on GitHub or report security issues privately through GitHub's **Report a vulnerability** tab before disclosing details in public issues. Include reproduction steps, affected files, and impact scope.
