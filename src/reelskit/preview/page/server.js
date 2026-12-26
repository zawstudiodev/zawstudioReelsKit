const RETRY_MS = 1000;

export const wait = (time) => new Promise((resolve) => setTimeout(resolve, time));

export const ask = async (address, question) => {
  const options = question === undefined ? {} : { method: "POST", body: JSON.stringify(question) };
  const answer = await fetch(address, { ...options, headers: { "X-Reels-Preview": "1" } });
  if (answer.ok) {
    return answer;
  }
  const isExplained = answer.headers.get("Content-Type") === "application/json";
  throw new Error(isExplained ? (await answer.json()).problem : `the preview answered with status ${answer.status}`);
};

const readNews = async (seen) => {
  try {
    return await (await ask(`state?seen=${seen}`)).json();
  } catch {
    return null;
  }
};

export const listen = async (apply, lose) => {
  let last = { session: "", number: 0 };
  for (;;) {
    const facts = await readNews(last.number);
    if (facts === null) {
      lose();
      await wait(RETRY_MS);
    } else if (last.session && last.session !== facts.session) {
      location.reload();
      return;
    } else {
      last = facts;
      apply(facts);
    }
  }
};
