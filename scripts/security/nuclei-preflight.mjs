/**
 * Fail closed before the expensive, rate-limited Nuclei scan.
 * Only constant status messages may leave the runner; HTTP headers are never logged.
 */
import { readFileSync, lstatSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const MAX_HEADERS_BYTES = 16_384;
const HTTP_STATUS = /^HTTP\/(?:1\.[01]|2|3)(?:\.\d+)?[ \t]+([0-9]{3})(?:[ \t]|$)/i;

export function verifyNucleiPreflight(status, rawHeaders) {
  if (typeof status !== "string" || !/^[0-9]{3}$/.test(status) ||
    typeof rawHeaders !== "string" || Buffer.byteLength(rawHeaders) > MAX_HEADERS_BYTES) {
    throw new Error("NUCLEI_PREFLIGHT_INVALID_INPUT");
  }

  // Proxy CONNECT or interim responses may precede the final HTTPS response.
  // Never accept a 200 from an intermediate block in place of the target response.
  const blocks = rawHeaders.replace(/\r\n/g, "\n").split(/\n[ \t]*\n/g).filter(Boolean);
  const last = blocks.at(-1)?.trim();
  const lines = last?.split("\n") ?? [];
  const match = HTTP_STATUS.exec(lines[0] ?? "");
  if (!match || match[1] !== status || Number(status) < 200 || Number(status) >= 300) {
    throw new Error("NUCLEI_PREFLIGHT_HTTP_BLOCKED");
  }

  for (const header of lines.slice(1)) {
    if (!header) continue;
    if (/^[ \t]/.test(header) || !/^[!#$%&'*+.^_\x60|~0-9A-Za-z-]+[ \t]*:/.test(header)) {
      throw new Error("NUCLEI_PREFLIGHT_INVALID_HEADERS");
    }
    const separator = header.indexOf(":");
    const name = header.slice(0, separator).trim().toLowerCase();
    const value = header.slice(separator + 1).trim().toLowerCase();
    if ((name === "x-vercel-mitigated" || name === "cf-mitigated") && value !== "none") {
      throw new Error("NUCLEI_PREFLIGHT_WAF_BLOCKED");
    }
    if (name === "www-authenticate" || name === "retry-after" || name === "x-vercel-challenge-token" || name === "cf-chl-out") {
      throw new Error("NUCLEI_PREFLIGHT_ACCESS_BLOCKED");
    }
  }
  return true;
}

function main(args) {
  if (args.length !== 2) throw new Error("NUCLEI_PREFLIGHT_USAGE");
  const [status, headersPath] = args;
  const stat = lstatSync(headersPath);
  if (!stat.isFile() || stat.isSymbolicLink() || stat.size > MAX_HEADERS_BYTES) {
    throw new Error("NUCLEI_PREFLIGHT_HEADERS_BUDGET");
  }
  verifyNucleiPreflight(status, readFileSync(headersPath, "utf8"));
  process.stdout.write("NUCLEI_PREFLIGHT_OK\n");
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  try {
    main(process.argv.slice(2));
  } catch {
    // No HTTP status detail, user identifiers, headers, URLs or server responses.
    console.error("NUCLEI_PREFLIGHT_BLOCKED: incomplete coverage; scanner NOT_RUN");
    process.exitCode = 1;
  }
}
