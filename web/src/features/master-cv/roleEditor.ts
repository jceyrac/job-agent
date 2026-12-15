// State helpers for the Master CV role editor (spec 052, US2). Pure and immutable,
// unit-tested without a DOM. The master text is personal data: nothing here logs it.
// The save is a whole-document PUT based on a version; ids of new items are filled by
// the server, never by the client.
import type { MasterBullet, MasterContent, MasterRole } from "./masterCvView";

export type RoleGroup = "always" | "optional";
export interface FieldError { path: string; message: string }

export function canEdit(webActionsEnabled: boolean): boolean {
  return webActionsEnabled === true;
}

export function findRole(
  c: MasterContent, roleId: string,
): { role: MasterRole; group: RoleGroup } | null {
  const a = (c.roles ?? []).find((r) => r.id === roleId);
  if (a) return { role: a, group: "always" };
  const o = (c.optional_roles ?? []).find((r) => r.id === roleId);
  return o ? { role: o, group: "optional" } : null;
}

function mapRole(c: MasterContent, roleId: string, fn: (r: MasterRole) => MasterRole): MasterContent {
  const map = (rs: MasterRole[] | undefined) => (rs ?? []).map((r) => (r.id === roleId ? fn(r) : r));
  return { ...c, roles: map(c.roles), optional_roles: map(c.optional_roles) };
}

const mapBullets = (r: MasterRole, fn: (b: MasterBullet[]) => MasterBullet[]): MasterRole =>
  ({ ...r, bullets: fn(r.bullets ?? []) });

export function editBullet(c: MasterContent, roleId: string, bulletId: string, text: string): MasterContent {
  return mapRole(c, roleId, (r) => mapBullets(r, (bs) => bs.map((b) => (b.id === bulletId ? { ...b, text } : b))));
}

export function addBullet(c: MasterContent, roleId: string, text: string): MasterContent {
  return mapRole(c, roleId, (r) => mapBullets(r, (bs) => [...bs, { text, use: "always" }]));
}

export function removeBullet(c: MasterContent, roleId: string, bulletId: string): MasterContent {
  return mapRole(c, roleId, (r) => mapBullets(r, (bs) => bs.filter((b) => b.id !== bulletId)));
}

export function setBulletUse(
  c: MasterContent, roleId: string, bulletId: string, use: "always" | "if_relevant",
): MasterContent {
  return mapRole(c, roleId, (r) => mapBullets(r, (bs) => bs.map((b) => (b.id === bulletId ? { ...b, use } : b))));
}

export function renameRole(c: MasterContent, roleId: string, title: string): MasterContent {
  return mapRole(c, roleId, (r) => ({ ...r, title }));
}

/** Move a role between "In every CV" (roles) and "Only if relevant" (optional_roles). */
export function setRoleUse(c: MasterContent, roleId: string, group: RoleGroup): MasterContent {
  const found = findRole(c, roleId);
  if (!found || found.group === group) return c;
  const without = (rs: MasterRole[] | undefined) => (rs ?? []).filter((r) => r.id !== roleId);
  return group === "optional"
    ? { ...c, roles: without(c.roles), optional_roles: [...(c.optional_roles ?? []), found.role] }
    : { ...c, optional_roles: without(c.optional_roles), roles: [...(c.roles ?? []), found.role] };
}

/** Temporary client-side id of a role being added; never sent (the server fills ids). */
export const NEW_ROLE_ID = "__new_role__";

/** Append an empty role to "In every CV" (V2: + Add on Experience). */
export function withNewRole(c: MasterContent): MasterContent {
  const role: MasterRole = { id: NEW_ROLE_ID, title: "", dates: "", sub: "", bullets: [] };
  return { ...c, roles: [...(c.roles ?? []), role] };
}

export function editRoleField(
  c: MasterContent, roleId: string, field: "title" | "dates" | "sub", value: string,
): MasterContent {
  return mapRole(c, roleId, (r) => ({ ...r, [field]: value }));
}

const withoutTempId = (rs: MasterRole[] | undefined) =>
  (rs ?? []).map((r) => {
    if (r.id !== NEW_ROLE_ID) return r;
    const { id: _drop, ...rest } = r;   // eslint-disable-line @typescript-eslint/no-unused-vars
    return rest as MasterRole;
  });

export function saveBody(basedOn: number, content: MasterContent) {
  return {
    based_on: basedOn,
    content: { ...content, roles: withoutTempId(content.roles), optional_roles: withoutTempId(content.optional_roles) },
  };
}

export function errorFor(errors: FieldError[], path: string): string | undefined {
  return errors.find((e) => e.path === path)?.message;
}

/** The server's errors for one role: its own fields and its bullets by index. */
export function roleErrors(
  c: MasterContent, roleId: string, errors: FieldError[],
): { title?: string; dates?: string; sub?: string; bullets: Record<number, string> } {
  const out: { title?: string; dates?: string; sub?: string; bullets: Record<number, string> } = { bullets: {} };
  const found = findRole(c, roleId);
  if (!found) return out;
  const list = found.group === "always" ? c.roles : c.optional_roles;
  const prefix = `${found.group === "always" ? "roles" : "optional_roles"}[${list.findIndex((r) => r.id === roleId)}]`;
  for (const f of ["title", "dates", "sub"] as const) {
    const m = errorFor(errors, `${prefix}.${f}`);
    if (m) out[f] = m;
  }
  for (const e of errors) {
    const m = new RegExp(`^${prefix.replace(/[[\]]/g, "\\$&")}\\.bullets\\[(\\d+)\\]`).exec(e.path);
    if (m) out.bullets[Number(m[1])] = e.message;
  }
  return out;
}

export type SaveOutcome =
  | { kind: "saved" }
  | { kind: "conflict"; currentVersion: number }
  | { kind: "invalid"; errors: FieldError[] }
  | { kind: "error" };

export function interpretSave(status: number, body: unknown): SaveOutcome {
  const b = (body ?? {}) as Record<string, unknown>;
  if (status >= 200 && status < 300) return { kind: "saved" };
  if (status === 409 && typeof b.current_version === "number") {
    return { kind: "conflict", currentVersion: b.current_version };
  }
  if (status === 422 && Array.isArray(b.errors)) {
    return { kind: "invalid", errors: b.errors as FieldError[] };
  }
  return { kind: "error" };
}

/** S6: after a 409 the person's text stays visible and copyable; reloading asks first. */
export function conflictView(draft: MasterContent, roleId: string, currentVersion: number) {
  const found = findRole(draft, roleId);
  const lines = found
    ? [found.role.title, `${found.role.dates} · ${found.role.sub}`, ...found.role.bullets.map((b) => `- ${b.text}`)]
    : [];
  return {
    banner: `The master CV changed elsewhere (now version ${currentVersion}). Your edit was not saved.`,
    copyableText: lines.join("\n"),
    reloadNeedsConfirmation: true,
    reloadConfirmMessage: "Reload the latest version? Your unsaved edit will be discarded.",
  };
}
