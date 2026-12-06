// The dashboard's side of its contract with the backend. openapi.json is the
// backend's schema, kept current by a backend test (`npm run openapi`). These
// tests check that every request the dashboard makes is one the backend
// serves, and that the fixtures the other tests stand in for the backend with
// have the backend's fields, types and values.
import { afterEach, expect, it, vi } from "vitest";
import * as api from "./api";
import {
  DECISION_LABELS,
  DOCUMENT_LABELS,
  STATUS_LABELS,
  TODO_LABELS,
} from "./format";
import openapi from "./openapi.json";
import {
  awaitingClaim,
  claim,
  claimRoutes,
  earlierClaims,
  finishedRun,
  paidClaim,
  queueClaims,
  run,
  steps,
} from "./testing";

interface Schema {
  $ref?: string;
  type?: string;
  enum?: unknown[];
  anyOf?: Schema[];
  items?: Schema;
  properties?: Record<string, Schema>;
}

interface Content {
  content?: Record<string, { schema: Schema } | undefined>;
}

interface Operation {
  parameters?: { name: string; in: string; schema: Schema }[];
  requestBody?: Content;
  responses: Record<string, Content | undefined>;
}

interface OpenApi {
  paths: Record<string, Record<string, Operation | undefined>>;
  components: { schemas: Record<string, Schema> };
}

const spec = openapi as OpenApi;

afterEach(() => {
  vi.unstubAllGlobals();
});

function resolve(schema: Schema): Schema {
  const name = schema.$ref?.replace("#/components/schemas/", "");
  return name === undefined ? schema : spec.components.schemas[name];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

const TYPES: Record<string, (value: unknown) => boolean> = {
  null: (value) => value === null,
  string: (value) => typeof value === "string",
  number: (value) => typeof value === "number",
  integer: (value) => Number.isInteger(value),
  boolean: (value) => typeof value === "boolean",
  array: (value) => Array.isArray(value),
  object: isRecord,
};

// How a value differs from a schema: a field the backend does not have, or a
// type or value it does not use. The dashboard may leave fields out.
function mismatches(value: unknown, schema: Schema, at = "body"): string[] {
  const resolved = resolve(schema);
  if (resolved.anyOf) {
    const fits = resolved.anyOf.some(
      (option) => mismatches(value, option, at).length === 0,
    );
    return fits ? [] : [`${at} fits none of its types`];
  }
  if (resolved.type !== undefined && !TYPES[resolved.type](value)) {
    return [`${at} is not ${resolved.type}`];
  }
  if (resolved.enum && !resolved.enum.includes(value)) {
    return [`${at} is not one of ${JSON.stringify(resolved.enum)}`];
  }
  const { items, properties } = resolved;
  if (Array.isArray(value) && items) {
    return value.flatMap((item, index) =>
      mismatches(item, items, `${at}[${String(index)}]`),
    );
  }
  if (isRecord(value) && properties) {
    return Object.entries(value).flatMap(([key, field]) =>
      key in properties
        ? mismatches(field, properties[key], `${at}.${key}`)
        : [`${at}.${key} is not in the backend's schema`],
    );
  }
  return [];
}

// The operation the backend serves for a method and path, preferring a fixed
// path such as /api/runs/latest to a template such as /api/runs/{run_id}, with
// the values of the template's parameters.
function route(method: string, path: string) {
  const matches = Object.keys(spec.paths).flatMap((template) => {
    const operation = spec.paths[template][method];
    const pattern = new RegExp(
      `^${template.replaceAll(/\{(\w+)\}/g, "(?<$1>[^/]+)")}$`,
    );
    const match = pattern.exec(path);
    return operation && match
      ? [{ template, operation, values: match.groups ?? {} }]
      : [];
  });
  return matches
    .toSorted(
      (a, b) => a.template.split("{").length - b.template.split("{").length,
    )
    .at(0);
}

function json(content: Content | undefined): Schema | undefined {
  return content?.content?.["application/json"]?.schema;
}

it("every request the dashboard makes is one the backend serves", async () => {
  const fetchMock = vi.fn<
    (path: string, init?: RequestInit) => Promise<Response>
  >(() => Promise.resolve(Response.json({})));
  vi.stubGlobal("fetch", fetchMock);
  // One entry for each function in api.ts, so a new one cannot be missed.
  const requests: Record<keyof typeof api, () => Promise<unknown>> = {
    fetchClaims: () => api.fetchClaims(),
    fetchClaim: () => api.fetchClaim("CLM-1002"),
    fetchSteps: () => api.fetchSteps("CLM-1002"),
    fetchPolicy: () => api.fetchPolicy("POL-2002"),
    fetchClaimHistory: () => api.fetchClaimHistory("CUS-3002"),
    fetchHandlers: () => api.fetchHandlers(),
    fetchLatestRun: () => api.fetchLatestRun(),
    fetchInstructions: () =>
      Promise.all([
        api.fetchInstructions("queue"),
        api.fetchInstructions("claim"),
      ]),
    signOff: () => api.signOff("CLM-1002", "HND-02"),
  };
  await Promise.all(Object.values(requests).map((request) => request()));

  const problems = fetchMock.mock.calls.flatMap(([path, init]) => {
    const method = init?.method ?? "GET";
    const found = route(method.toLowerCase(), path);
    if (found === undefined) return [`${method} ${path} is not served`];
    const parameters = (found.operation.parameters ?? []).flatMap(
      (parameter) =>
        parameter.in === "path" && parameter.schema.enum
          ? mismatches(found.values[parameter.name], parameter.schema, path)
          : [],
    );
    const schema = json(found.operation.requestBody);
    const body =
      typeof init?.body === "string" && schema
        ? mismatches(JSON.parse(init.body), schema, `${method} ${path}`)
        : [];
    return [...parameters, ...body];
  });
  expect(problems).toEqual([]);
  expect(fetchMock).toHaveBeenCalledTimes(10);
});

const responses: [string, unknown][] = [
  ["/api/claims", queueClaims],
  ...[claim, awaitingClaim, paidClaim].flatMap((current) =>
    Object.entries(claimRoutes(current)),
  ),
  ["/api/claims/CLM-1002/steps", steps],
  ["/api/customers/CUS-3002/claim-history", earlierClaims],
  ["/api/runs/latest", run],
  ["/api/runs/latest", finishedRun],
  ["/api/runs/latest", null],
];

it.each(responses)(
  "the fixture for %s is what the backend sends",
  (path, body) => {
    const found = route("get", path);
    const schema = json(found?.operation.responses["200"]);
    expect(schema, `GET ${path} sends no JSON`).toBeDefined();
    expect(mismatches(body, schema ?? {})).toEqual([]);
  },
);

function values(model: string, field: string): unknown[] {
  const schema = spec.components.schemas[model].properties?.[field] ?? {};
  return resolve(schema).enum ?? [];
}

it.each([
  ["claim status", STATUS_LABELS, values("Claim", "status")],
  ["decision", DECISION_LABELS, values("Decision", "decision")],
  ["to-do status", TODO_LABELS, values("Todo", "status")],
  ["document", DOCUMENT_LABELS, values("SectionRead", "document")],
])("there is a label for each %s the backend sends", (_, labels, sent) => {
  expect(new Set(Object.keys(labels))).toEqual(new Set(sent));
});
