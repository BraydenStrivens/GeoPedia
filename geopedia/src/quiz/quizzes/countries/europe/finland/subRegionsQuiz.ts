import type { FeatureQuiz } from "@/types/quiz";

import { FINLAND_SUB_REGION_QUESTIONS } from "./data/admin";

const description =
  `Learn Finland's ${FINLAND_SUB_REGION_QUESTIONS.length} sub-regions (seutukunnat). ` +
  `Sub-regions are given by their Finnish name. Swedish names are used only where every member municipality is Swedish-speaking or bilingual, ` +
  `with both names given as (Finnish / Swedish), while the Åland sub-regions use Swedish alone.`;

export const finlandSubRegionsQuiz: FeatureQuiz = {
  id: "finland-sub-regions",
  name: "Seutukunnat - Sub-regions",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "finland-sub-regions",

  answerProperty: "name",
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

  questions: FINLAND_SUB_REGION_QUESTIONS,
};
