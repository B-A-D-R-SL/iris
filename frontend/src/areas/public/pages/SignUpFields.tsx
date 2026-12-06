// AI contribution: 50% or more AI-generated
/** The US-02 sign-up fields (Figma R02, adapted). */
import { Anchor, Checkbox, Group, PasswordInput, Radio, Stack } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { TextField } from "../../../shared/forms";
import { useFieldWrapper } from "../../../shared/forms/fieldProps";
import { usePageLanguage, type SignUpForm } from "./signUpForm";

interface FieldsProps {
  form: SignUpForm;
  pending: boolean;
}

function PasswordFields({ form, pending }: FieldsProps) {
  const { t } = useTranslation();
  const password = useFieldWrapper({
    label: t("auth.signup.password"),
    description: t("auth.invitation.passwordHelp"),
    error: form.errors.password,
  });
  const confirmation = useFieldWrapper({
    label: t("auth.signup.passwordConfirm"),
    error: form.errors.passwordConfirm,
  });
  const visibility = { "aria-label": t("auth.passwordReset.togglePasswordVisibility") };
  return (
    <>
      <PasswordInput
        {...form.getInputProps("password")}
        {...password}
        aria-invalid={Boolean(password.error)}
        name="password"
        autoComplete="new-password"
        visibilityToggleButtonProps={visibility}
        disabled={pending}
      />
      <PasswordInput
        {...form.getInputProps("passwordConfirm")}
        {...confirmation}
        aria-invalid={Boolean(confirmation.error)}
        name="password_confirm"
        autoComplete="new-password"
        visibilityToggleButtonProps={visibility}
        disabled={pending}
      />
    </>
  );
}

function LanguageField({ form, pending }: FieldsProps) {
  const { t } = useTranslation();
  const pageLanguage = usePageLanguage();
  return (
    <Radio.Group
      value={form.values.preferredLanguage ?? pageLanguage}
      onChange={(value) => form.setFieldValue("preferredLanguage", value === "en" ? "en" : "fr")}
      label={t("auth.signup.preferredLanguage")}
      description={t("auth.signup.languageHelp")}
      name="preferred_language"
    >
      <Group mt="xs">
        <Radio value="fr" label={t("auth.signup.languageFr")} lang="fr" disabled={pending} />
        <Radio value="en" label={t("auth.signup.languageEn")} lang="en" disabled={pending} />
      </Group>
    </Radio.Group>
  );
}

/** The terms open in a new tab so the form keeps what was typed. */
function TermsField({ form, pending }: FieldsProps) {
  const { t } = useTranslation();
  return (
    <Stack gap={4}>
      <Checkbox
        {...form.getInputProps("acceptTerms", { type: "checkbox" })}
        label={t("auth.signup.acceptTerms")}
        name="accept_terms"
        aria-required
        // Mantine links the error text but does not mark the box invalid.
        aria-invalid={Boolean(form.errors.acceptTerms)}
        disabled={pending}
      />
      <Anchor href="/privacy" target="_blank" rel="noopener noreferrer" size="sm">
        {t("auth.signup.readTerms")}
      </Anchor>
    </Stack>
  );
}

export function SignUpFields({ form, pending }: FieldsProps) {
  const { t } = useTranslation();
  return (
    <>
      <TextField
        {...form.getInputProps("email")}
        label={t("auth.signup.email")}
        name="email"
        type="email"
        autoComplete="email"
        disabled={pending}
      />
      <PasswordFields form={form} pending={pending} />
      <LanguageField form={form} pending={pending} />
      <TermsField form={form} pending={pending} />
    </>
  );
}
