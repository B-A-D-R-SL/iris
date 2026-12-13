// AI contribution: 50% or more AI-generated
import { useMemo } from "react";
import { useTranslation } from "react-i18next";

export interface Filters {
  household: string;
  actor: string;
  from: string;
  to: string;
}
export const emptyFilters: Filters = { household: "", actor: "", from: "", to: "" };

export function useAuditLabels(): Record<string, string> {
  const { t } = useTranslation();
  return {
    admin: t("audit.search.roleAdmin"),
    intake_worker: t("audit.search.roleIntake"),
    store_staff: t("audit.search.roleStoreStaff"),
    store_manager: t("audit.search.roleStoreManager"),
    beneficiary: t("audit.search.roleBeneficiary"),
    system: t("audit.search.roleSystem"),
    view: t("audit.search.actionView"),
    create: t("audit.search.actionCreate"),
    update: t("audit.search.actionUpdate"),
    submit: t("audit.search.actionSubmit"),
    decision: t("audit.search.actionDecision"),
    rule_published: t("audit.search.actionRulePublished"),
    suspend: t("audit.search.actionSuspend"),
    reactivate: t("audit.search.actionReactivate"),
    deactivate: t("audit.search.actionDeactivate"),
    link_account: t("audit.search.actionLinkAccount"),
    invite: t("audit.search.actionInvite"),
    approved: t("audit.search.outcomeApproved"),
    rejected: t("audit.search.outcomeRejected"),
    review_required: t("audit.search.outcomeReview"),
    eligible: t("audit.search.outcomeEligible"),
    ineligible: t("audit.search.outcomeIneligible"),
    household: t("audit.search.targetHousehold"),
    rule_set_version: t("audit.search.targetRuleSetVersion"),
    store: t("audit.search.targetStore"),
    invitation: t("audit.search.targetInvitation"),
    user: t("audit.search.targetUser"),
  };
}

export function useAuditFormatter(locale: string): Intl.DateTimeFormat {
  return useMemo(
    () =>
      new Intl.DateTimeFormat(locale, {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "America/Montreal",
      }),
    [locale],
  );
}
