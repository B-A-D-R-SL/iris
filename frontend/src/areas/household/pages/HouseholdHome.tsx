// AI contribution: 50% or more AI-generated
import { Button, Group, Paper, Stack, Text, Title } from "@mantine/core";
import { IconFileInfo } from "@tabler/icons-react";
import { useTranslation } from "react-i18next";

import {
  HouseholdHomeSessionError,
  type HouseholdHomeSummary,
  useHouseholdHome,
} from "../../../features/households/homeApi";
import { useCurrentUser } from "../../../shared/auth/currentUser";
import { formatDate } from "../../../shared/forms/formats";
import {
  AppBar,
  EmptyState,
  ErrorState,
  LoadingState,
  Notice,
  StatusBadge,
} from "../../../shared/ui";

function FileStatusCard({ summary }: { summary: HouseholdHomeSummary }) {
  const { t, i18n } = useTranslation();
  const { status, expires_at: expiry, days_left: days, show_renewal: showRenewal } = summary;

  return (
    <Stack>
      <Paper withBorder p="md">
        <Stack gap="sm">
          <Title order={2} size="h3">
            {t("household.home.file")}
          </Title>
          <Group gap="sm">
            <Text>{t("household.home.status")}</Text>
            <StatusBadge record="household" status={status} />
          </Group>
          {expiry === null ? (
            <Text c="dimmed">
              {t(
                status === "approved"
                  ? "household.home.noApprovedExpiry"
                  : "household.home.noExpiry",
              )}
            </Text>
          ) : (
            <Stack gap={4}>
              <Text>{t("household.home.expiry", { date: formatDate(expiry, i18n.language) })}</Text>
              {days !== null && (
                <Text c="dimmed">
                  {t(days === 1 ? "household.home.daysLeftOne" : "household.home.daysLeftOther", {
                    count: days,
                  })}
                </Text>
              )}
            </Stack>
          )}
        </Stack>
      </Paper>
      {showRenewal && (
        <Notice type="warning" title={t("household.home.renewalTitle")}>
          <Stack gap="xs" align="flex-start">
            <Text size="sm">{t("household.home.renewalUnavailable")}</Text>
            <Button disabled>{t("household.home.renew")}</Button>
          </Stack>
        </Notice>
      )}
    </Stack>
  );
}

export function HouseholdHome() {
  const { t } = useTranslation();
  const { data: user, refetch: refetchUser } = useCurrentUser();
  const { data, isPending, isError, error, refetch } = useHouseholdHome(user?.id);

  async function retry() {
    if (error instanceof HouseholdHomeSessionError) {
      const { data: current } = await refetchUser();
      if (current?.role !== "beneficiary" || current.id !== user?.id) return;
    }
    await refetch();
  }

  let content;
  if (isPending) content = <LoadingState />;
  else if (isError) content = <ErrorState onRetry={() => void retry()} />;
  else if (data === null) {
    content = (
      <EmptyState
        icon={IconFileInfo}
        title={t("household.home.noFile")}
        description={t("household.home.noFileDescription")}
      />
    );
  } else content = <FileStatusCard summary={data} />;

  return (
    <>
      <AppBar title={t("app.householdNav.home")} />
      <Stack px="md" py="lg" maw={640} mx="auto">
        {content}
      </Stack>
    </>
  );
}
