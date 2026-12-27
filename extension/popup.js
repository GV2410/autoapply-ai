const API_BASE = "http://127.0.0.1:8000";
let candidateProfile = null;
let proposedFields = [];
let activeTabId = null;
let activePageUrl = null;

const statusEl = document.getElementById("status");
const previewEl = document.getElementById("preview");
const fieldsEl = document.getElementById("fields");
const applyBtn = document.getElementById("applyBtn");
const undoBtn = document.getElementById("undo");

function setStatus(message){ statusEl.textContent = message; }

async function getActiveTab(){
  const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
  if(!tab?.id || !/^https?:/.test(tab.url || "")){
    throw new Error("Open a normal http/https job application page first.");
  }
  return tab;
}

async function injectContentScript(tabId){
  await chrome.scripting.executeScript({
    target:{tabId},
    files:["content.js"]
  });
}

async function executePageFunction(tabId, func, args=[]){
  const results=await chrome.scripting.executeScript({target:{tabId},func,args});
  return results?.[0]?.result;
}

function renderPreview(fields){
  fieldsEl.replaceChildren();
  proposedFields=fields || [];
  for(const item of proposedFields){
    const row=document.createElement("div");
    row.className="field";
    const checkbox=document.createElement("input");
    checkbox.type="checkbox";
    checkbox.checked=true;
    checkbox.dataset.signature=item.signature;
    checkbox.addEventListener("change",updateApplyState);
    const label=document.createElement("label");
    const title=document.createElement("strong");
    title.textContent=item.label || item.key.replaceAll("_"," ");
    const value=document.createElement("small");
    value.textContent=item.value;
    label.append(title,value);
    row.append(checkbox,label);
    fieldsEl.append(row);
  }
  previewEl.hidden=false;
  document.getElementById("summary").textContent=proposedFields.length
    ? proposedFields.length+" supported fields detected. Uncheck anything you do not want filled. Existing values are left untouched."
    : "No recognised empty fields were found. Add clear labels to the form or complete your profile in AutoApply AI.";
  updateApplyState();
}

function updateApplyState(){
  const selected=fieldsEl.querySelectorAll("input[type=checkbox]:checked").length;
  applyBtn.disabled=selected===0;
  applyBtn.textContent=selected ? "Fill "+selected+" selected fields" : "Select fields to fill";
}

document.getElementById("previewBtn").addEventListener("click",async()=>{
  const button=document.getElementById("previewBtn");
  button.disabled=true;
  setStatus("Connecting to your local AutoApply profile...");
  try{
    const tab=await getActiveTab();
    activeTabId=tab.id;
    activePageUrl=tab.url;
    const response=await fetch(API_BASE+"/api/extension/profile");
    const data=await response.json();
    if(!response.ok) throw new Error(data.detail || "Could not load your AutoApply profile.");
    candidateProfile=data.profile;
    await injectContentScript(activeTabId);
    const fields=await executePageFunction(activeTabId,(profile)=>window.autoApplyBuildPreview?.(profile) || [],[candidateProfile]);
    renderPreview(fields);
    setStatus("Preview ready. Nothing has been changed on the page.");
  }catch(error){
    setStatus(error.message+" Start the AutoApply backend and save your profile first.");
  }finally{
    button.disabled=false;
  }
});

applyBtn.addEventListener("click",async()=>{
  const selected=[...fieldsEl.querySelectorAll("input[type=checkbox]:checked")].map(el=>el.dataset.signature);
  if(!selected.length || !candidateProfile || activeTabId===null)return;
  applyBtn.disabled=true;
  try{
    const result=await executePageFunction(activeTabId,(profile,signatures,expectedUrl)=>window.autoApplyFillSelected?.(profile,signatures,expectedUrl) || {filled:0,skipped:signatures.length},[candidateProfile,selected,activePageUrl]);
    setStatus("Filled "+(result?.filled||0)+" fields. Skipped "+(result?.skipped||0)+". Review the page carefully; AutoApply did not submit the application.");
    undoBtn.style.display=(result?.filled||0)>0?"block":"none";
    if(result?.filled>0) undoBtn.dataset.enabled="true";
  }catch(error){
    setStatus("Could not fill the selected fields: "+error.message);
  }finally{
    updateApplyState();
  }
});

undoBtn.addEventListener("click",async()=>{
  try{
    const result=await executePageFunction(activeTabId,()=>window.autoApplyUndo?.() || {undone:0});
    setStatus("Undid "+(result?.undone||0)+" autofilled fields. Fields changed after autofill were left untouched.");
    undoBtn.style.display="none";
  }catch(error){setStatus("Undo could not run: "+error.message)}
});
