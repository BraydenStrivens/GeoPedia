/**
 * Administrative quiz for Spain's municipalities.
 *
 * Supports hierarchical grouping by autonomous community
 * and province to make studying municipalities more manageable.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SPAIN_MUNICIPALITY_QUESTIONS } from "./data/admin";

const description = `Learn the ${SPAIN_MUNICIPALITY_QUESTIONS.length.toLocaleString()} municipalities (municipios) of Spain.`;

export const spainMunicipalitiesQuiz: FeatureQuiz = {
  id: "spain-municipalities",
  name: "Municipios (Municipalities)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "spain-municipalities",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "autonomous_community",
        label: "Autonomous Community",
        valueType: "string",
      },
      {
        property: "province",
        label: "Province",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: SPAIN_MUNICIPALITY_QUESTIONS,
};
