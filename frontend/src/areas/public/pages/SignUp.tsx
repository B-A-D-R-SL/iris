// AI contribution: 50% or more AI-generated
/** "/sign-up" (US-02, Figma R02 adapted): create an online account, then confirm its email. */
import { Button, Stack, Text, Title } from "@mantine/core";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate } from "react-router";

import { signUp, SignUpError, type SignUpErrorCode } from "../../../features/accounts/signup";
import { useCurrentUser } from "../../../shared/auth/currentUser";
import { homePathFor } from "../../../shared/auth/roles";
import { validationMessage } from "../../../shared/forms";
import { Notice } from "../../../shared/ui";
import { CheckEmail } from "./CheckEmail";
import { SignUpFields } from "./SignUpFields";
import { usePageLanguage, useSignUpForm, type SignUpValues } from "./signUpForm";

type Failure = { code: SignUpErrorCode | "checkForm" };

/** Refusals the visitor fixes in a field; the others go in the notice. */
const FIELD_OF: Partial<Record<SignUpErrorCode, keyof SignUpValues>> = {
  invalidEmail: "email",
  weakPassword: "password",
  termsRequired: "acceptTerms",
};

/** Focus on each failed submission while leaving ordinary field edits alone. */
function FailureNotice({ failure }: { failure: Failure | null }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (failure) ref.current?.focus();
  }, [failure]);
  if (!failure) return null;
  return (
    <div ref={ref} tabIndex={-1}>
      <Notice type="error">{t(`auth.signup.${failure.code}`)}</Notice>
    </div>
  );
}

function useSignUp() {
  const pageLanguage = usePageLanguage();
  const [failure, setFailure] = useState<Failure | null>(null);
  // An edit answers the notice; field errors stay with their fields.
  const form = useSignUpForm(() => setFailure(null));
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);

  async function send({ email, password, preferredLanguage, acceptTerms }: SignUpValues) {
    if (submitting.current) return;
    submitting.current = true;
    setPending(true);
    setFailure(null);
    const address = email.trim();
    const language = preferredLanguage ?? pageLanguage;
    try {
      await signUp(
        { email: address, password, preferredLanguage: language, acceptTerms },
        pageLanguage,
      );
      form.setValues({ password: "", passwordConfirm: "" });
      setSentTo(address);
    } catch (error) {
      const code = error instanceof SignUpError ? error.code : "unavailable";
      const field = FIELD_OF[code];
      if (field) form.setFieldError(field, validationMessage(`auth.signup.${code}`));
      else setFailure({ code });
    } finally {
      submitting.current = false;
      setPending(false);
    }
  }

  return {
    form,
    sentTo,
    failure,
    pending,
    submit: (event: FormEvent<HTMLFormElement>) =>
      form.onSubmit(send, () => setFailure({ code: "checkForm" }))(event),
    changeEmail: () => setSentTo(null),
  };
}

export function SignUp() {
  const { t } = useTranslation();
  const { data: user } = useCurrentUser();
  const signup = useSignUp();

  if (user) return <Navigate to={homePathFor(user.role)} replace />;
  if (signup.sentTo !== null) {
    return <CheckEmail email={signup.sentTo} onChangeEmail={signup.changeEmail} />;
  }
  return (
    <Stack gap="lg">
      <Stack gap="xs">
        <Title order={1}>{t("auth.signup.title")}</Title>
        <Text>{t("auth.signup.intro")}</Text>
      </Stack>
      <FailureNotice failure={signup.failure} />
      <form onSubmit={signup.submit} noValidate>
        <Stack gap="md">
          <SignUpFields form={signup.form} pending={signup.pending} />
          <Button type="submit" loading={signup.pending} fullWidth>
            {t("auth.signup.submit")}
          </Button>
          <Button component={Link} to="/" variant="subtle" fullWidth>
            {t("auth.signup.back")}
          </Button>
        </Stack>
      </form>
    </Stack>
  );
}
