// AI contribution: 50% or more AI-generated
import { describe, expect, it } from "vitest";

import { managerProfile } from "../../test/storeProfile";
import { StoreProfileFailed } from "./profileApi";
import {
  profileChanges,
  profileFieldErrors,
  profileModifiedFields,
  profileRules,
  profileValues,
} from "./profileForm";
import { DAYS, HOURS_INVALID } from "./storeForm";

describe("the manager's four editable fields", () => {
  it("ignores identity and status properties even when mixed into a draft", () => {
    const initial = profileValues(managerProfile);
    const draft = {
      ...initial,
      email: " new@commerce.example ",
      name: "Other",
      city: "Other",
      is_active: false,
    };
    expect(profileChanges(initial, draft)).toEqual({ email: "new@commerce.example" });
    expect(profileChanges(initial, { ...initial, phone: ` ${initial.phone} ` })).toEqual({});
  });

  it("clears optional instructions with null and sends a whole changed week without notes", () => {
    const initial = profileValues(managerProfile);
    const draft = {
      ...initial,
      pickup_instructions: "  ",
      hours: { ...initial.hours, sun: { closed: false, open: "09:00", close: "12:00" } },
    };
    const changes = profileChanges(initial, draft);
    expect(changes.pickup_instructions).toBeNull();
    expect(Object.keys(changes.opening_hours ?? {}).sort()).toEqual([...DAYS].sort());
    expect(changes.opening_hours).not.toHaveProperty("notes");
    expect(changes.opening_hours?.sun).toEqual({ open: "09:00", close: "12:00" });
    expect(profileModifiedFields(initial, draft)).toEqual(
      new Set(["pickup_instructions", "hours.sun"]),
    );
  });

  it("requires the first UI save to replace an unset schedule", () => {
    const initial = profileValues({
      ...managerProfile,
      opening_hours: {
        mon: null,
        tue: null,
        wed: null,
        thu: null,
        fri: null,
        sat: null,
        sun: null,
        notes: "Lun-ven 8h-20h",
      },
    });
    expect(DAYS.every((day) => initial.hours[day].open === "" && !initial.hours[day].closed)).toBe(
      true,
    );
    expect(profileRules().hours(initial.hours)).toBe(HOURS_INVALID);
    expect(initial).not.toHaveProperty("notes");
  });

  it("checks contact formats, text limits and opening-hour boundaries", () => {
    const rules = profileRules();
    expect(rules.phone("invalid")).toHaveProperty("props.messageKey", "shared.validation.phone");
    expect(rules.email("invalid")).toHaveProperty("props.messageKey", "shared.validation.email");
    expect(rules.pickup_instructions("x".repeat(300))).toBeNull();
    expect(rules.pickup_instructions("x".repeat(301))).toMatchObject({
      props: { messageKey: "shared.validation.textMax", values: { max: 300 } },
    });
    const initial = profileValues(managerProfile);
    expect(
      rules.hours({ ...initial.hours, mon: { closed: false, open: "20:00", close: "08:00" } }),
    ).toBe(HOURS_INVALID);
    const closed = Object.fromEntries(
      DAYS.map((day) => [day, { closed: true, open: "", close: "" }]),
    ) as typeof initial.hours;
    expect(rules.hours(closed)).toBe(HOURS_INVALID);
  });

  it("maps only editable server field errors into the manager form", () => {
    expect(
      profileFieldErrors(
        new StoreProfileFailed(400, "Invalid", {
          phone: ["Invalid phone"],
          opening_hours: ["Invalid hours"],
          name: ["Forbidden"],
        }),
      ),
    ).toEqual({ phone: "Invalid phone", hours: "Invalid hours" });
    expect(profileFieldErrors(new StoreProfileFailed(403))).toEqual({});
  });
});
