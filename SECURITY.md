# Security Policy

The security and responsible handling of information are important to QuantVex. This document explains the project's current security status and how to report a suspected vulnerability.

## 1. Project security status

QuantVex is a pre-alpha development project and is not intended for production use.

| Item | Current position |
|---|---|
| Project maturity | Pre-alpha; under active development. |
| Security certification | No security certification has been completed. |
| Independent security audit | No independent security audit has been completed. |
| Stable supported releases | No stable supported releases are currently available. |
| Security maintenance commitments | Formal maintenance commitments have not yet been established. |

Do not rely on QuantVex to protect sensitive production data or to operate as a trusted public service.

## 2. Reporting a vulnerability

Please report suspected security vulnerabilities privately.

> [!CAUTION]
> Do not publish vulnerability details, exploit instructions, credentials, access tokens, private keys or personal information in public issues, discussions, pull requests or other public channels.

### Preferred reporting route

If GitHub's private vulnerability reporting feature is enabled for this repository, use it to submit your report.

### Alternative contact route

If private vulnerability reporting is unavailable:

1. Do not post the technical details publicly.
2. Contact the repository owner through an established private channel.
3. If you do not have a private contact route, use the repository owner's [GitHub profile](https://github.com/veriklarnexus) to request one.
4. Do not include technical vulnerability details in that public contact request.

### What to include in a private report

A useful report may include:

| Information | What to provide |
|---|---|
| **Affected area** | The component or feature involved and, if known, the relevant version or commit. |
| **Potential impact** | A concise explanation of what could happen. |
| **Reproduction details** | Steps or evidence, provided privately and only where safe. |
| **Supporting material** | Relevant logs or files with secrets and personal information removed. |
| **Workaround** | Any mitigation you know of, if applicable. |

Please share only the information needed to explain and investigate the issue. Do not send live credentials or unrelated personal data.

## 3. Coordinated disclosure

Please allow reasonable time for investigation and coordinated handling before disclosing a vulnerability publicly.

We will review reports as project capacity allows. No response time, remediation deadline or service level is guaranteed. Please do not assume that a report has been received or resolved until this has been confirmed through the private communication channel.

## 4. Supported versions

There are currently no stable supported releases. Development builds are provided for limited evaluation and ongoing development.

| Release type | Security support |
|---|---|
| Stable releases | None currently available. |
| Development builds | May change frequently and are not covered by a formal security maintenance commitment. |

This policy may be updated as the project matures and release support is established.

## 5. Security limitations and safe use

QuantVex is under active development. Security-sensitive behavior may be incomplete, may change and may not have been independently verified.

Keep these precautions in mind:

- Do not place real credentials or sensitive production information in source code, examples, test data, logs or public reports.
- Do not expose development installations as trusted public services.
- Treat successful installation or passing tests as functional checks, not as proof of security.
- Review the permissions and behavior of tools, dependencies and integrations before using them.
- If a secret is exposed, treat it as compromised and revoke or rotate it. Removing the visible copy alone is not sufficient.

## 6. Third-party components

Dependencies, bundled runtimes and third-party materials may introduce security or licensing risks. Their presence in the development repository should not be interpreted as a guarantee that every component has been independently audited.

Report suspected vulnerabilities in third-party components through the private reporting route above when they affect QuantVex or its use.

## 7. Policy updates

This policy may change as QuantVex develops, release practices mature and security processes become more established. Please refer to this document for the current reporting guidance.

---

For general collaboration enquiries, see [CONTRIBUTING.md](CONTRIBUTING.md). Security reports should use the private routes described in this policy.
