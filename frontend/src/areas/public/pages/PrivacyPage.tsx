// AI contribution: 50% or more AI-generated
import { Anchor, Card, List, Stack, Text, Title } from "@mantine/core";
import { useTranslation } from "react-i18next";

const policySections = [
  "purposes",
  "noticeReading",
  "eligibility",
  "priority",
  "location",
] as const;
const retentionItems = [
  "retentionNotices",
  "retentionNoticeDetails",
  "retentionHouseholds",
  "retentionPartnerApplications",
  "retentionEmails",
  "retentionAudit",
  "retentionChats",
  "retentionClosedAccounts",
] as const;
const rightsItems = ["rightAccess", "rightReview", "rightConsent", "rightClosure"] as const;

function PrivacyContact() {
  const { t } = useTranslation();

  return (
    <Card component="section" withBorder radius="md" padding="md">
      <Stack gap="xs">
        <Title order={2} size="h3">
          {t("public.privacy.contactTitle")}
        </Title>
        <Text>{t("public.privacy.contactOfficer")}</Text>
        <Anchor href="mailto:president@badr.ca">{t("public.privacy.contactEmail")}</Anchor>
        <Anchor href="tel:+15143245341">{t("public.privacy.contactPhone")}</Anchor>
        <Text>{t("public.privacy.contactAddress")}</Text>
      </Stack>
    </Card>
  );
}

export function PrivacyPage() {
  const { t } = useTranslation();

  return (
    <Stack component="article" gap="xl">
      <Stack gap="xs">
        <Title order={1}>{t("privacy.common.privacyPolicy")}</Title>
        <Text>{t("public.privacy.intro")}</Text>
      </Stack>
      {policySections.map((section) => (
        <Stack component="section" gap="xs" key={section}>
          <Title order={2} size="h3">
            {t(`public.privacy.${section}Title`)}
          </Title>
          <Text>{t(`public.privacy.${section}Text`)}</Text>
        </Stack>
      ))}
      <Stack component="section" gap="xs">
        <Title order={2} size="h3">
          {t("public.privacy.retentionTitle")}
        </Title>
        <Text>{t("public.privacy.retentionText")}</Text>
        <List spacing="xs">
          {retentionItems.map((key) => (
            <List.Item key={key}>{t(`public.privacy.${key}`)}</List.Item>
          ))}
        </List>
      </Stack>
      <Stack component="section" gap="xs">
        <Title order={2} size="h3">
          {t("public.privacy.rightsTitle")}
        </Title>
        <Text>{t("public.privacy.rightsText")}</Text>
        <List spacing="xs">
          {rightsItems.map((key) => (
            <List.Item key={key}>{t(`public.privacy.${key}`)}</List.Item>
          ))}
        </List>
      </Stack>
      <PrivacyContact />
    </Stack>
  );
}
