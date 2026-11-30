// AI contribution: 50% or more AI-generated
/** A manager's draft and its four-field PATCH allowlist; no identity or status writes. */
import { allOf, hasLength, isEmail, isPhone, isRequired } from "../../shared/forms";
import type { ManagerStoreChanges, ManagerStoreProfile } from "./profileApi";
import { StoreProfileFailed } from "./profileApi";
import {
  DAYS,
  HOURS_INVALID,
  hoursErrors,
  toHoursValues,
  toOpeningHours,
  type StoreFormValues,
} from "./storeForm";

export type StoreProfileValues = Pick<
  StoreFormValues,
  "phone" | "email" | "pickup_instructions" | "hours"
>;

export function profileValues(profile: ManagerStoreProfile): StoreProfileValues {
  return {
    phone: profile.phone,
    email: profile.email,
    pickup_instructions: profile.pickup_instructions ?? "",
    hours: toHoursValues(profile.opening_hours),
  };
}

export function profileRules() {
  return {
    phone: allOf(isRequired(), isPhone()),
    email: allOf(isRequired(), isEmail(), hasLength({ max: 254 })),
    pickup_instructions: hasLength({ max: 300 }),
    hours: (hours: StoreProfileValues["hours"]) =>
      Object.keys(hoursErrors(hours)).length ? HOURS_INVALID : null,
  };
}

function writableHours(hours: StoreProfileValues["hours"]) {
  const { notes, ...week } = toOpeningHours(hours);
  void notes;
  return week;
}

export function profileChanges(
  initial: StoreProfileValues,
  values: StoreProfileValues,
): ManagerStoreChanges {
  const changes: ManagerStoreChanges = {};
  for (const field of ["phone", "email"] as const) {
    if (values[field].trim() !== initial[field].trim()) changes[field] = values[field].trim();
  }
  const instructions = values.pickup_instructions.trim();
  if (instructions !== initial.pickup_instructions.trim()) {
    changes.pickup_instructions = instructions || null;
  }
  const hours = writableHours(values.hours);
  if (JSON.stringify(hours) !== JSON.stringify(writableHours(initial.hours))) {
    changes.opening_hours = hours;
  }
  return changes;
}

export function profileFieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof StoreProfileFailed) || error.status !== 400) return {};
  const errors: Record<string, string> = {};
  for (const field of ["phone", "email", "pickup_instructions", "opening_hours"] as const) {
    const message = error.fields[field]?.[0];
    if (message) errors[field === "opening_hours" ? "hours" : field] = message;
  }
  return errors;
}

export function profileModifiedFields(
  initial: StoreProfileValues,
  values: StoreProfileValues,
): Set<string> {
  const changes = profileChanges(initial, values);
  const fields = new Set(Object.keys(changes).filter((field) => field !== "opening_hours"));
  const before = writableHours(initial.hours);
  const after = writableHours(values.hours);
  for (const day of DAYS) {
    if (JSON.stringify(before[day]) !== JSON.stringify(after[day])) fields.add(`hours.${day}`);
  }
  return fields;
}
