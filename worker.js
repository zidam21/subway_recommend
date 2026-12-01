const runtimeUrl = "https://cdn.jsdelivr.net/pyodide/v0.29.4/full/";

async function prepareEngine() {
  const archive = fetch(new URL("./network.zip", self.location.href)).then(response => {
    if (!response.ok) {
      throw new Error(`network.zip returned ${response.status}`);
    }
    return response.arrayBuffer();
  });
  const runtime = Promise.resolve().then(() => {
    importScripts(`${runtimeUrl}pyodide.js`);
    return loadPyodide({ indexURL: runtimeUrl });
  });
  const [pyodide, buffer] = await Promise.all([runtime, archive]);
  pyodide.unpackArchive(buffer, "zip", { extractDir: "/app" });
  pyodide.runPython("import sys\nsys.path.insert(0, '/app')\nfrom web_bridge import dispatch_json");
  return pyodide.globals.get("dispatch_json");
}

let engine;

self.addEventListener("message", async ({ data }) => {
  const { id, ...request } = data;
  let dispatch;
  try {
    engine ??= prepareEngine();
    dispatch = await engine;
  } catch (error) {
    engine = undefined;
    console.error(error);
    self.postMessage({ id, error: "노선 데이터와 계산 엔진을 불러오지 못했습니다." });
    return;
  }

  try {
    const result = JSON.parse(dispatch(JSON.stringify(request)));
    self.postMessage({ id, result });
  } catch (error) {
    console.error(error);
    self.postMessage({ id, error: "계산 중 오류가 발생했습니다. 입력한 조건을 확인해 주세요." });
  }
});
