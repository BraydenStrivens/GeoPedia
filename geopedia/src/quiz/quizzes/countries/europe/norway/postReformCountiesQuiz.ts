import type { FeatureQuiz } from "@/types/quiz";

import { NORWAY_POST_REFORM_COUNTY_QUESTIONS } from "./data/postReformAdmin";

const description =
  `Learn Norway's ${NORWAY_POST_REFORM_COUNTY_QUESTIONS.length} counties (fylker) as they have existed since the 2024 county reform. ` +
  `The reform split Viken into Østfold, Akershus, and Buskerud, Vestfold og Telemark into Vestfold and Telemark, and Troms og Finnmark into Troms and Finnmark. `;

export const norwayPostReformCountiesQuiz: FeatureQuiz = {
  id: "norway-post-reform-counties",
  name: "Fylker - Counties (Post-Reform)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "norway-post-reform-counties",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: NORWAY_POST_REFORM_COUNTY_QUESTIONS,
};
