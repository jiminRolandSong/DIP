// Request authentication shared with dip/signing.py. See test/vectors.json.

const VERSION = "DIP-HMAC-SHA256-V1";
const text = new TextEncoder();

export interface Key {
  name: string;
  secret: CryptoKey;
}

export interface Claim {
  timestamp: string;
  nonce: string;
  host: string;
  method: string;
  path: string;
  client: string;
  body: Uint8Array;
  authorization: string;
}

const hex = (bytes: ArrayBuffer) =>
  Array.from(new Uint8Array(bytes), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");

const digest = async (bytes: Uint8Array) =>
  hex(await crypto.subtle.digest("SHA-256", bytes));

/** Parse <name>.<32 random bytes as unpadded base64url>. */
export async function importKey(value: string): Promise<Key> {
  const match = /^([a-z0-9-]{1,16})\.([A-Za-z0-9_-]{43})$/.exec(value);
  if (!match) throw new Error("Expected an ingress key as name.secret");
  const raw = atob(match[2]!.replaceAll("-", "+").replaceAll("_", "/") + "=");
  return {
    name: match[1]!,
    secret: await crypto.subtle.importKey(
      "raw",
      Uint8Array.from(raw, (c) => c.charCodeAt(0)),
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["sign"],
    ),
  };
}

/** 128 random bits as unpadded base64url. */
export function nonce(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return btoa(String.fromCharCode(...bytes))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .slice(0, 22);
}

/** Only these headers carry identity to the gateway. */
export async function sign(
  key: Key,
  claim: Claim,
): Promise<Record<string, string>> {
  const body = await digest(claim.body);
  const canonical = [
    VERSION,
    key.name,
    claim.timestamp,
    claim.nonce,
    claim.host,
    claim.method,
    claim.path,
    claim.client,
    body,
    await digest(text.encode(claim.authorization)),
  ].join("\n");
  const signature = await crypto.subtle.sign(
    "HMAC",
    key.secret,
    text.encode(canonical),
  );
  return {
    "X-DIP-Key": key.name,
    "X-DIP-Timestamp": claim.timestamp,
    "X-DIP-Nonce": claim.nonce,
    "X-DIP-Client": claim.client,
    "X-DIP-Body": body,
    "X-DIP-Signature": hex(signature),
  };
}
