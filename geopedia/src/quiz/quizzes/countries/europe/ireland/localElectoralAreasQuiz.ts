/**
 * Feature quiz for the Local Electoral Areas of Ireland.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_LOCAL_ELECTORAL_AREA_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${IRELAND_LOCAL_ELECTORAL_AREA_QUESTIONS.length} Local Electoral Areas (LEAs) of Ireland. ` +
  `These areas are used to elect representatives to local authorities. ` +
  `Their names frequently correspond to towns, cities, and local neighborhoods.`;

export const irelandLocalElectoralAreasQuiz: FeatureQuiz = {
  id: "ireland-local-electoral-areas",
  name: "Local Electoral Areas",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ireland-local-electoral-areas",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "province",
        label: "Province",
        valueType: "string",
      },
      {
        property: "county",
        label: "County",
        valueType: "string",
      },
      {
        property: "local_authority",
        label: "Local Authority",
        valueType: "string",
      },
      {
        property: "municipal_district",
        label: "Municipal District",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: IRELAND_LOCAL_ELECTORAL_AREA_QUESTIONS,
};
