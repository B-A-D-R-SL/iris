// AI contribution: 50% or more AI-generated
/** "/verify-email/:key" (US-02): confirm an online account's email with the emailed link. */
import { Anchor, Button, Stack, Text, Title } from "@mantine/core";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router";

import { confirmEmail, SignUpError, type SignUpErrorCode } from "../../../features/accounts/signup";
import { useAuth } from "../../../shared/auth/authContext";
import { homePathFor } from "../../../shared/auth/roles";
import { logger } from "../../../shared/logger";
import { Notice } from "../../../shared/ui";

type Outcome = { code: "confirmed" | SignUpErrorCode };

function SignInLink() {
  const { t } = useTranslation();
  return (
    <Anchor component={Link} to="/sign-in">
      {t("auth.common.signIn")}
    </Anchor>
  );
}

/** Success is announced as a status; a failure takes focus on each press. */
function OutcomeNotice({ outcome }: { outcome: Outcome | null }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (outcome && outcome.code !== "confirmed") ref.current?.focus();
  }, [outcome]);
  if (!outcome) return null;
  if (outcome.code === "confirmed") {
    return <Notice type="success">{t("auth.verifyEmail.confirmed")}</Notice>;
  }
  return (
    <div ref={ref} tabIndex={-1}>
      <Notice type="error">{t(`auth.verifyEmail.${outcome.code}`)}</Notice>
    </div>
  );
}

function useConfirmation(key: string) {
  const { i18n } = useTranslation();
  const { retryProfile } = useAuth();
  const navigate = useNavigate();
  const [pending, setPending] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  // Whether the visitor is still on this page when a slow confirmation ends.
  const onPage = useRef(true);
  useEffect(() => {
    onPage.current = true;
    return () => {
      onPage.current = false;
    };
  }, []);

  async function confirm() {
    setPending(true);
    setOutcome(null);
    try {
      if ((await confirmEmail(key, i18n.language)) === "signedIn") {
        // Confirmed either way: without a profile, the person signs in next.
        const user = await retryProfile().catch(() => {
          logger.warning("email_confirmation_profile_unavailable");
          return null;
        });
        if (!onPage.current) return;
        if (user) return navigate(homePathFor(user.role), { replace: true });
      }
      setOutcome({ code: "confirmed" });
    } catch (error) {
      setOutcome({ code: error instanceof SignUpError ? error.code : "unavailable" });
    } finally {
      setPending(false);
    }
  }

  return { pending, outcome, confirm };
}

/** A button, not a confirmation on load, so mail scanners opening the link confirm nothing. */
function ConfirmEmail({ confirmKey }: { confirmKey: string }) {
  const { t } = useTranslation();
  const { pending, outcome, confirm } = useConfirmation(confirmKey);
  const finished = outcome?.code === "confirmed" || outcome?.code === "invalidLink";
  return (
    <>
      <OutcomeNotice outcome={outcome} />
      {finished ? (
        <SignInLink />
      ) : (
        <>
          <Text>{t("auth.verifyEmail.text")}</Text>
          <Button onClick={() => void confirm()} loading={pending} fullWidth>
            {t("auth.verifyEmail.submit")}
          </Button>
        </>
      )}
    </>
  );
}

export function VerifyEmail() {
  const { t } = useTranslation();
  const { key } = useParams();
  // Keep the key in memory only, as the password reset page does.
  const [confirmKey] = useState(key ?? "");
  const navigate = useNavigate();
  useEffect(() => {
    if (key) navigate("/verify-email", { replace: true });
  }, [key, navigate]);
  return (
    <Stack gap="lg">
      <Title order={1}>{t("auth.verifyEmail.title")}</Title>
      {confirmKey ? (
        <ConfirmEmail confirmKey={confirmKey} />
      ) : (
        <>
          <Notice type="error">{t("auth.verifyEmail.invalidLink")}</Notice>
          <SignInLink />
        </>
      )}
    </Stack>
  );
}
