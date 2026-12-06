// AI contribution: 50% or more AI-generated
import { Checkbox, SimpleGrid } from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { DateField, PhoneField, TextField } from "../../../../shared/forms";
import { SelectField } from "./SelectField";
import type { WalkInFormValues } from "./walkInForm";

type HolderStepProps = {
  form: UseFormReturnType<WalkInFormValues>;
};

const holderKey = "household.registrationHolder";

const nameFields = [
  { name: "firstName", translation: "firstName" },
  { name: "lastName", translation: "lastName" },
] as const;

/** Step 1: the file holder's details, then the in-person identity check and consent. */
export function HolderStep({ form }: HolderStepProps) {
  return (
    <>
      <HolderFields form={form} />
      <HolderChecks form={form} />
    </>
  );
}

/** Name, date of birth, phone, optional email and preferred language. */
function HolderFields({ form }: HolderStepProps) {
  const { t } = useTranslation();

  const languageOptions = [
    { value: "fr", label: t("staff.walkIn.languageFr") },
    { value: "en", label: t("staff.walkIn.languageEn") },
  ];

  return (
    <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
      {nameFields.map(({ name, translation }) => (
        <TextField
          key={name}
          label={t(`${holderKey}.${translation}`)}
          autoComplete="off"
          {...form.getInputProps(name)}
        />
      ))}

      <DateField {...form.getInputProps("dateOfBirth")} label={t(`${holderKey}.dateOfBirth`)} />

      <PhoneField {...form.getInputProps("phone")} label={t(`${holderKey}.phone`)} />

      <TextField
        {...form.getInputProps("email")}
        label={t(`${holderKey}.email`)}
        type="email"
        optional
        autoComplete="off"
        description={t("staff.walkIn.emailHelp")}
      />

      <SelectField
        {...form.getInputProps("preferredLanguage")}
        label={t(`${holderKey}.preferredLanguage`)}
        description={t("staff.walkIn.languageHelp")}
        data={languageOptions}
      />
    </SimpleGrid>
  );
}

/** The two required boxes: identity checked in person, and consent to data processing. */
function HolderChecks({ form }: HolderStepProps) {
  const { t } = useTranslation();

  return (
    <>
      <Checkbox
        {...form.getInputProps("identityChecked", { type: "checkbox" })}
        mt="lg"
        size="md"
        aria-required
        label={t("staff.walkIn.identityCheckedInPerson")}
        description={t("staff.walkIn.identityHelp")}
      />

      <Checkbox
        {...form.getInputProps("consentGiven", { type: "checkbox" })}
        mt="md"
        size="md"
        aria-required
        label={t("household.registrationConsent.consentDataProcessing")}
        description={t("staff.walkIn.consentHelp")}
      />
    </>
  );
}
