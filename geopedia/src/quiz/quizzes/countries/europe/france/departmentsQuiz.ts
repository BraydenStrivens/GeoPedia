/**
 * Administrative quiz for France's departments.
 *
 * Supports grouping departments by region.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FRANCE_DEPARTMENT_QUESTIONS } from "./data/admin";

const description = `Learn the ${FRANCE_DEPARTMENT_QUESTIONS.length} departments of metropolitan France.`;

export const franceDepartmentsQuiz: FeatureQuiz = {
  id: "france-departments",
  name: "Départements (Departments)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "france-departments",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: FRANCE_DEPARTMENT_QUESTIONS,
};
