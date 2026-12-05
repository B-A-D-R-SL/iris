// AI contribution: 50% or more AI-generated
/** The US-02 sign-up form's values and client checks (the fields are in SignUpFields.tsx). */
import { useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { allOf, hasLength, isEmail, isRequired, validationMessage } from "../../../shared/forms";

export interface SignUpValues {
  email: string;
  password: string;
  passwordConfirm: string;
  /** null until the visitor picks one: the page's language is used. */
  preferredLanguage: "fr" | "en" | null;
  acceptTerms: boolean;
}

/** The screen's language, French unless the visitor switched it. */
export function usePageLanguage(): "fr" | "en" {
  return useTranslation().i18n.resolvedLanguage === "en" ? "en" : "fr";
}

/** Client checks mirror the server's for quick feedback; the server still decides. */
export function useSignUpForm(onValuesChange?: () => void) {
  return useForm<SignUpValues>({
    onValuesChange,
    initialValues: {
      email: "",
      password: "",
      passwordConfirm: "",
      preferredLanguage: null,
      acceptTerms: false,
    },
    validateInputOnBlur: true,
    validate: {
      email: allOf(isRequired(), isEmail(), hasLength({ max: 254 })),
      // allauth drops spaces around the password, as at sign-in: they do not count.
      password: (value) =>
        isRequired()(value) ||
        (value.trim().length < 10 ? validationMessage("auth.invitation.passwordTooShort") : null),
      passwordConfirm: (value, values) =>
        isRequired()(value) ||
        (value === values.password ? null : validationMessage("auth.invitation.passwordMismatch")),
      acceptTerms: (value) => (value ? null : validationMessage("auth.signup.termsRequired")),
    },
  });
}

export type SignUpForm = ReturnType<typeof useSignUpForm>;
