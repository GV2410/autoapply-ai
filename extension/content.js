// User-triggered form assistant. It never submits forms and never fills
// password, file, hidden, checkbox, radio or submit controls.
(() => {
  let lastApplied = [];
  const FIELD_SELECTOR = [
    "input:not([type=hidden]):not([type=password]):not([type=file]):not([type=submit]):not([type=button]):not([type=reset]):not([type=checkbox]):not([type=radio])",
    "textarea"
  ].join(",");

  function visibleFields(){
    return [...document.querySelectorAll(FIELD_SELECTOR)].filter(el =>
      el.getClientRects().length > 0 &&
      !el.disabled && !el.readOnly &&
      !el.closest('[aria-hidden="true"]')
    );
  }

  function fieldLabel(el){
    const linked = el.getAttribute("aria-labelledby");
    const linkedText = linked ? linked.split(/\s+/).map(id=>document.getElementById(id)?.innerText||"").join(" ") : "";
    const labels = el.labels ? [...el.labels].map(label=>label.innerText).join(" ") : "";
    return [labels, linkedText, el.getAttribute("aria-label"), el.getAttribute("placeholder"), el.name, el.id, el.autocomplete]
      .filter(Boolean).join(" ").replace(/\s+/g," ").trim();
  }

  function normalized(value){
    return String(value||"").toLowerCase().replace(/[_-]+/g," ").replace(/[^a-z0-9+.# ]/g," ").replace(/\s+/g," ").trim();
  }

  function mapField(el, profile){
    const label=normalized(fieldLabel(el));
    const type=normalized(el.type);
    if(!label || /password|confirm|otp|one time|verification|captcha|company|employer|salary|notice period|resume upload|attach file/.test(label)) return null;

    const fullName=String(profile.full_name||"").trim();
    const nameParts=fullName.split(/\s+/);
    const firstName=nameParts[0]||"";
    const lastName=nameParts.length>1?nameParts.slice(1).join(" "):"";
    const candidates=[
      {key:"email",value:profile.email,patterns:[/\bemail\b/,/e mail/]},
      {key:"phone",value:profile.phone,patterns:[/\bphone\b/,/mobile number/,/telephone/]},
      {key:"linkedin_url",value:profile.linkedin_url,patterns:[/linkedin/]},
      {key:"github_url",value:profile.github_url,patterns:[/github/]},
      {key:"portfolio_url",value:profile.portfolio_url,patterns:[/portfolio/,/personal website/,/website url/,/personal site/]},
      {key:"graduation_year",value:profile.graduation_year,patterns:[/graduation year/,/year of graduation/,/passing year/]},
      {key:"first_name",value:firstName,patterns:[/first name/,/given name/]},
      {key:"last_name",value:lastName,patterns:[/last name/,/family name/,/surname/]},
      {key:"full_name",value:fullName,patterns:[/full name/,/applicant name/,/candidate name/,/^name$/,/your name/]},
      {key:"education",value:profile.education,patterns:[/degree/,/highest qualification/,/education/]},
      {key:"skills",value:profile.skills,patterns:[/skills/,/technical skills/]},
      {key:"location",value:profile.location,patterns:[/city/,/current location/,/preferred location/]},
    ];
    const found=candidates.find(item=>item.value && item.patterns.some(pattern=>pattern.test(label)));
    if(!found) return null;
    if(type==="url" && !/url|linkedin|github|website|portfolio/.test(label)) return null;
    return {key:found.key,value:String(found.value),label:fieldLabel(el)||found.key,type:el.type||el.tagName.toLowerCase()};
  }

  function signature(el){
    return [el.tagName.toLowerCase(),el.type||"",el.name||"",el.id||"",normalized(fieldLabel(el))].join("|");
  }

  window.autoApplyInspect = function(){
    return {count:visibleFields().length,fields:visibleFields().map((el,index)=>({index,label:fieldLabel(el),type:el.type||el.tagName.toLowerCase()}))};
  };

  window.autoApplyBuildPreview = function(profile){
    return visibleFields().map((el,index)=>{
      if(String(el.value||"").trim()) return null;
      const mapped=mapField(el,profile||{});
      if(!mapped) return null;
      return {index,signature:signature(el),key:mapped.key,label:mapped.label,type:mapped.type,value:mapped.value};
    }).filter(Boolean);
  };

  window.autoApplyFillSelected = function(profile, selectedSignatures, expectedUrl){
    if(expectedUrl && location.href !== expectedUrl){
      return {filled:0,skipped:(selectedSignatures||[]).length,error:"The page changed after preview. Preview the current application form again."};
    }
    const wanted=new Set(selectedSignatures||[]);
    const fields=visibleFields();
    const changes=[];
    let skipped=0;
    for(const el of fields){
      const sig=signature(el);
      if(!wanted.has(sig)) continue;
      if(String(el.value||"").trim() || el.disabled || el.readOnly){skipped++;continue;}
      const mapped=mapField(el,profile||{});
      if(!mapped){skipped++;continue;}
      const oldValue=el.value;
      const prototype=Object.getPrototypeOf(el);
      const setter=Object.getOwnPropertyDescriptor(prototype,"value")?.set;
      if(setter) setter.call(el,mapped.value); else el.value=mapped.value;
      el.dispatchEvent(new Event("input",{bubbles:true}));
      el.dispatchEvent(new Event("change",{bubbles:true}));
      changes.push({el,oldValue,newValue:mapped.value});
    }
    lastApplied=changes;
    return {filled:changes.length,skipped};
  };

  window.autoApplyUndo = function(){
    let undone=0;
    for(const item of lastApplied){
      if(item.el.isConnected && item.el.value===item.newValue){
        const prototype=Object.getPrototypeOf(item.el);
        const setter=Object.getOwnPropertyDescriptor(prototype,"value")?.set;
        if(setter) setter.call(item.el,item.oldValue); else item.el.value=item.oldValue;
        item.el.dispatchEvent(new Event("input",{bubbles:true}));
        item.el.dispatchEvent(new Event("change",{bubbles:true}));
        undone++;
      }
    }
    lastApplied=[];
    return {undone};
  };
})();
