/**
 * Feature quiz for learning Finland's road numbering zones.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FINLAND_ROAD_ZONE_QUESTIONS } from "./data/roads";

const description =
  `Learn Finland's ${FINLAND_ROAD_ZONE_QUESTIONS.length} road numbering zones. ` +
  `The first digit of regional roads (seututiet, 3 digits) and connecting roads (yhdystiet, 4 digits) shows where they are, ` +
  `from 1 on the south coast to 9 in Lapland and eastern Kainuu, so road 2451 and road 245 are both in zone 2. ` +
  `Main roads with 1 or 2 digits are numbered nationally and are not included, and Åland has its own road numbering. ` +
  `The zones are approximated from the 3- and 4-digit roads in OpenStreetMap.`;

export const finlandRoadZonesQuiz: FeatureQuiz = {
  id: "finland-road-zones",
  name: "Tienumerot - Road Number Zones",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "finland-road-zones",

  answerProperty: "zone",
  answerType: "single",

  questions: FINLAND_ROAD_ZONE_QUESTIONS,
};
