// AI contribution: 50% or more AI-generated
import { Button, Checkbox, Group, Modal, Stack } from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { MoneyField, TextField } from "../../shared/forms";
import { Notice } from "../../shared/ui";
import type { StaffCategory } from "./adminApi";
import type { CategoryFormValues } from "./categoryForm";
import { useCategorySave } from "./useCategorySave";

type CategoryDialogProps = {
  /** The category being edited, or null to add a new one. */
  category: StaffCategory | null;
  onClose: () => void;
  onSaved: (category: StaffCategory) => void;
};

type CategoryFieldsProps = {
  form: UseFormReturnType<CategoryFormValues>;
  adding: boolean;
};

const adminKey = "category.admin";

/** Add or edit a category in a dialog (US-35). The code is read-only when editing. */
export function CategoryDialog({ category, onClose, onSaved }: CategoryDialogProps) {
  const { t } = useTranslation();
  const { form, adding, problem, save, saving } = useCategorySave(category, onSaved);

  return (
    <Modal
      opened
      onClose={onClose}
      title={t(`${adminKey}.${adding ? "addTitle" : "editTitle"}`)}
      size="lg"
    >
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          save();
        }}
      >
        <Stack gap="md">
          {problem && (
            <Notice type="error" title={t(`${adminKey}.notSaved`)}>
              {problem}
            </Notice>
          )}

          <CategoryFields form={form} adding={adding} />

          <Group justify="flex-end" gap="sm">
            <Button variant="subtle" onClick={onClose}>
              {t(`${adminKey}.cancel`)}
            </Button>
            <Button type="submit" loading={saving}>
              {t(`${adminKey}.save`)}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

/** Code, French and English names, whether it is food, and the default value. */
function CategoryFields({ form, adding }: CategoryFieldsProps) {
  const { t } = useTranslation();

  return (
    <>
      <TextField
        {...form.getInputProps("code")}
        label={t("category.list.code")}
        description={t(`${adminKey}.${adding ? "codeHelp" : "codeLocked"}`)}
        readOnly={!adding}
        maxLength={64}
        autoComplete="off"
      />

      <TextField
        {...form.getInputProps("nameFr")}
        label={t(`${adminKey}.nameFr`)}
        maxLength={150}
        autoComplete="off"
      />

      <TextField
        {...form.getInputProps("nameEn")}
        label={t(`${adminKey}.nameEn`)}
        maxLength={150}
        autoComplete="off"
      />

      <Checkbox
        {...form.getInputProps("isFood", { type: "checkbox" })}
        size="md"
        label={t(`${adminKey}.isFood`)}
        description={t(`${adminKey}.isFoodHelp`)}
      />

      <MoneyField
        {...form.getInputProps("defaultValueCents")}
        label={t("category.list.defaultValue")}
        description={t(`${adminKey}.defaultValueHelp`)}
      />
    </>
  );
}
