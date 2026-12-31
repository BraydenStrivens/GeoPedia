/**
 * Feature quiz for learning Ukraine's regional internet domains.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UKRAINE_DOMAIN_QUESTIONS } from "./data/domains";

const description =
  `Learn Ukraine's ${UKRAINE_DOMAIN_QUESTIONS.length} regional internet domains, ` +
  `which often appear in website addresses on signs and shopfronts (example.ck.ua). ` +
  `Most oblasts have a 2-letter domain. Lviv, Crimea, Sevastopol and Kyiv use named domains instead ` +
  `(Kyiv also uses .kyiv.ua), and Kyiv Oblast has none. ` +
  `Many oblasts also have domains spelled out from their capital, such as .cherkasy.ua or .odessa.ua.`;

export const ukraineDomainsQuiz: FeatureQuiz = {
  id: "ukraine-domains",
  name: "Internet Domains",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "ukraine-domains",

  answerProperty: "domain",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: UKRAINE_DOMAIN_QUESTIONS,
};
