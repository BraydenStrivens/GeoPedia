/**
 * Feature quiz for learning Sweden's bus stop sign designs by county.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SWEDEN_BUS_STOP_QUESTIONS } from "./data/busStops";

const description =
  `Learn Sweden's 21 counties (län) by their bus stop signs, with ${SWEDEN_BUS_STOP_QUESTIONS.length} signs in total. ` +
  `Each county's public transport authority uses its own sign design, and some counties have several. ` +
  `Very useful for GeoGuessr, where a bus stop sign can narrow your location down to a single county.`;

export const swedenBusStopsQuiz: FeatureQuiz = {
  id: "sweden-bus-stops",
  name: "Busshållplatser - Bus Stops",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "sweden-counties",

  answerProperty: "bus_stop_ids",
  answerType: "multiple",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  imageSizeMultiplier: 2,

  questions: SWEDEN_BUS_STOP_QUESTIONS,
};
