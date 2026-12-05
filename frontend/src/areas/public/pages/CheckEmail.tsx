// AI contribution: 50% or more AI-generated
/** After signup (US-02, Figma R14 adapted to a link): the email must be confirmed first. */
import { Anchor, Button, Stack, Text, Title } from "@mantine/core";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { Notice } from "../../../shared/ui";

export function CheckEmail({ email, onChangeEmail }: { email: string; onChangeEmail: () => void }) {
  const { t } = useTranslation();
  const heading = useRef<HTMLHeadingElement>(null);
  // The form the visitor submitted is gone: move focus to what replaced it.
  useEffect(() => heading.current?.focus(), []);
  return (
    <Stack gap="lg">
      <Title order={1} ref={heading} tabIndex={-1}>
        {t("auth.signup.checkTitle")}
      </Title>
      <Text>{t("auth.signup.checkText", { email })}</Text>
      <Notice type="info" title={t("auth.signup.notReceivedTitle")}>
        {t("auth.signup.notReceivedText")}
      </Notice>
      <Anchor component={Link} to="/sign-in">
        {t("auth.common.signIn")}
      </Anchor>
      {/* The same answer covers an email that already has an account (no enumeration). */}
      <Anchor component={Link} to="/forgot-password">
        {t("auth.common.forgotPassword")}
      </Anchor>
      <Button variant="subtle" onClick={onChangeEmail} fullWidth>
        {t("auth.signup.changeEmail")}
      </Button>
    </Stack>
  );
}
