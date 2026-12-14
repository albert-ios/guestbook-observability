import http from "k6/http";
import { check } from "k6";

export const options = {
  scenarios: {
    load: {
      executor: "constant-arrival-rate",
      rate: 30,
      timeUnit: "1s",
      duration: "75s",
      preAllocatedVUs: 10,
      maxVUs: 50,
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
  },
};

export default function () {
  const response = http.get((__ENV.BASE_URL || "http://localhost:8000") + "/messages");
  check(response, { "status 200": (r) => r.status === 200 });
}
