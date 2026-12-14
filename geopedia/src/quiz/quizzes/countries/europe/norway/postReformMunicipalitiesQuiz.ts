import type { FeatureQuiz } from "@/types/quiz";

import { NORWAY_POST_REFORM_MUNICIPALITY_QUESTIONS } from "./data/postReformAdmin";

const description =
  `Learn Norway's ${NORWAY_POST_REFORM_MUNICIPALITY_QUESTIONS.length} municipalities (kommuner) as they have existed since the 2024 reform, grouped by the post-reform counties. ` +
  `Municipalities with official Sámi or Kven names are shown with the Norwegian name first, e.g. Kautokeino / Guovdageaidnu, as both names commonly appear on signs. ` +
  `Municipalities sharing a name are distinguished the Norwegian way by adding their county, e.g. Herøy i Nordland and Herøy i Møre og Romsdal.`;

export const norwayPostReformMunicipalitiesQuiz: FeatureQuiz = {
  id: "norway-post-reform-municipalities",
  name: "Kommuner - Municipalities (Post-Reform)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "norway-post-reform-municipalities",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "county",
        label: "County",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: NORWAY_POST_REFORM_MUNICIPALITY_QUESTIONS,
};
