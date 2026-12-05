/**
 * Administrative quiz for Belgium's municipalities.
 *
 * Supports grouping by region, province, arrondissement,
 * and official naming language.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { BELGIUM_MUNICIPALITY_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${BELGIUM_MUNICIPALITY_QUESTIONS.length} municipalities of Belgium using the 2025 administrative boundaries. ` +
  `Names are displayed in Dutch, French, or German according to each municipality's linguistic area. ` +
  `In bilingual Brussels, differing Dutch and French names are separated by a "/" (Dutch first, French second).`;

export const belgiumMunicipalitiesQuiz: FeatureQuiz = {
  id: "belgium-municipalities",
  name: "Municipalities",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "belgium-municipalities",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
      {
        property: "province",
        label: "Province",
        valueType: "string",
      },
      {
        property: "arrondissement",
        label: "Arrondissement",
        valueType: "string",
      },
      {
        property: "language",
        label: "Language",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: BELGIUM_MUNICIPALITY_QUESTIONS,
};
