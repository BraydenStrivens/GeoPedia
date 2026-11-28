/**
 * Quiz configuration for New Zealand's electoral wards.
 *
 * Duplicate ward names are disambiguated using their parent
 * territorial authority or local board area.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NEW_ZEALAND_WARD_QUESTIONS } from "./data/admin";

const description =
  `Learn 232 electoral wards throughout New Zealand. ` +
  `Wards are subdivisions used for local council elections and ` +
  `are often named after towns, suburbs, or geographic areas. `;

export const newZealandWardsQuiz: FeatureQuiz = {
  id: "new-zealand-wards",
  name: "Wards",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "new-zealand-wards",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "island",
        label: "Island",
        valueType: "string",
      },
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
      {
        property: "territorial_authority",
        label: "Territorial Authority / Local Board",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: NEW_ZEALAND_WARD_QUESTIONS,
};
