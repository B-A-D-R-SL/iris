// AI contribution: 50% or more AI-generated
/**
 * Form state and save request behind the category dialog (US-35): checks the
 * form, creates or updates the category, and turns a refusal into field errors
 * or a message shown at the top of the dialog.
 */

import { useForm } from "@mantine/form";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { CategoryFailed, createCategory, updateCategory, type StaffCategory } from "./adminApi";
import {
  EMPTY_CATEGORY,
  categoryErrors,
  fromCategory,
  serverErrors,
  toChanges,
  toNewCategory,
  type CategoryFormValues,
} from "./categoryForm";

const adminKey = "category.admin";

/** `category` is the one being edited, or null to add a new one. */
export function useCategorySave(
  category: StaffCategory | null,
  onSaved: (category: StaffCategory) => void,
) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage === "en" ? "en" : "fr";
  const adding = category === null;

  const form = useForm<CategoryFormValues>({
    initialValues: category ? fromCategory(category) : EMPTY_CATEGORY,
  });
  const [problem, setProblem] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: (values: CategoryFormValues) =>
      adding
        ? createCategory(toNewCategory(values), language)
        : updateCategory(category.code, toChanges(values), language),
    onSuccess: onSaved,
    onError: (error) => {
      if (error instanceof CategoryFailed && error.status === 400) {
        const { errors, other } = serverErrors(error.fields);
        form.setErrors(errors);
        setProblem(other.length > 0 ? other.join(" ") : null);
      } else if (error instanceof CategoryFailed) {
        setProblem(error.message || t(`${adminKey}.saveError`));
      } else {
        setProblem(t(`${adminKey}.networkError`));
      }
    },
  });

  const save = () => {
    setProblem(null);
    const errors = categoryErrors(form.values, { adding });
    if (Object.keys(errors).length > 0) {
      form.setErrors(errors);
      return;
    }
    form.clearErrors();
    mutation.mutate(form.values);
  };

  return { form, adding, problem, save, saving: mutation.isPending };
}
