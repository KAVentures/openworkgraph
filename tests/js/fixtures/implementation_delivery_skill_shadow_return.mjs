export function shadowReturnFixtures({S,Z,L,B,F,R,C,M,Q,J,H,V,A,createObserver,bundleBody,remediationFixtures,mixedFixtures,mixedFleetFixtures,hashText,caseCustomizer=null,observationCustomizer=null}){
  const {scenario,following,append,report,handoffSpec,p,repin}=mixedFleetFixtures({S,Z,L,B,F,R,C,M,Q,J,remediationFixtures,mixedFixtures});
  const obs=createObserver(hashText);
  const flags=Object.fromEntries(['project_identity_verified','operator_identity_verified','case_representativeness_verified',
    'case_source_association_verified','policy_compliance_verified','client_discovery_verified','client_permissions_verified',
    'skill_invocation_verified','business_outcome_verified','deployment_verified','execution_authorized',
    'external_sharing_authorized','actual_shadow_test_authorized','blindness_guaranteed'].map(k=>[k,false]));
  let fixture;
  async function setup(){
    if(fixture)return fixture;
    const g=await scenario(),inputs=await following(g),ledger=await append(g,g.ledger,{independent:true}),r=await report(g,ledger,inputs);
    const handoff=await J.makeShadowDesignHandoff(inputs,ledger,ledger.ledger_sha256,r,r.report_sha256,handoffSpec(r),true);
    const bundle=g.f.inputs.order.original_project_bundle,audit=g.f.final,names=['Read'];
    const cases=await Promise.all(handoff.rows.map((x,i)=>({case_id:'case_'+i,skill_name:x.skill_name,case_type:'representative',
      task_sha256:hashText('/'+x.skill_name+' sample'),policy_record_sha256:p('6'),reviewed_tool_names_sha256:null,
      reviewed_tool_count:1,review_rubric_sha256:p('7'),source_check_spec_sha256:p('8'),case_review_sha256:p('9')})));
    for(const c of cases)c.reviewed_tool_names_sha256=await H.reviewedToolScopeDigest(names);
    if(caseCustomizer)for(const c of cases)Object.assign(c,caseCustomizer(c));
    const roster=await H.makeShadowCaseRoster(inputs,ledger,ledger.ledger_sha256,r,r.report_sha256,handoff,handoff.handoff_sha256,
      {reviewer_id:'case_reviewer',review_record_sha256:p('f'),cases},true);
    const basis={roster,rosterPin:roster.roster_sha256,handoff,handoffPin:handoff.handoff_sha256,bundle,bundlePin:bundle.bundle_sha256,
      collectionPin:bundle.handoff_sha256,audit,auditPin:audit.audit_sha256};
    const verified=await V.inspectCaseBasis(basis);
    const specs=[];
    for(const [i,c] of roster.cases.entries()){
      const skill=roster.skills.find(s=>s.skill_name===c.skill_name),entry=verified.checked.verified.find(v=>v.row.package_sha256===skill.desired_package_sha256),
        row=entry.row,m=entry.checked.manifest;
      const extraction=await S.seal('openworkgraph.native-skill-archive-extraction.v1',{inspection_sha256:row.inspection_sha256,
        archive_file_sha256:row.archive_file_sha256,package_sha256:row.package_sha256,name:m.name,exact_extracted_members_verified:true,
        installation_performed:false,source_authenticity_verified:false,client_permissions_verified:false,deployment_verified:false,
        execution_authorized:false},'extraction_sha256');
      const stage={skill_name:row.skill_name,package_sha256:row.package_sha256,archive_file_sha256:row.archive_file_sha256,
        inspection_sha256:row.inspection_sha256,extraction_sha256:extraction.extraction_sha256,exact_staged_package_verified:true};
      const setup=await S.seal('openworkgraph.native-skill-project-receipt.v1',{operation:'review',package_sha256:row.package_sha256,
        packet_sha256:m.packet_sha256,proposal_sha256:m.proposal_sha256,skill_relative_path:'.claude/skills/'+row.skill_name+'/SKILL.md',
        skill_sha256:skill.desired_skill_sha256,exact_installed_file_checked:true,skill_present_after_operation:true,project_isolation_verified:false,
        client_discovery_verified:false,skill_invocation_verified:false,client_permissions_verified:false,deployment_verified:false,
        business_outcome_verified:false,execution_authorized:false},'receipt_sha256');
      const setupFile=hashText(S.canonical(setup)+'\n');
      const plan=obs.prepare({capture_id:'00000000-0000-4000-8000-'+String(i+1).padStart(12,'0'),
        declared_client_version:'2.0.0',setup,setup_pin:setup.receipt_sha256,setup_file_sha256:setupFile,
        installed_skill_sha256:skill.desired_skill_sha256,project_path:'/local/project',task_text:'/'+c.skill_name+' sample',
        task_sha256:c.task_sha256,policy_record_sha256:c.policy_record_sha256,reviewed_tool_names:names,prepared_at_ms:1000,confirm_isolated:true});
      const preparation=await S.seal(V.PREPARATION,{...Object.fromEntries(['roster_sha256','shadow_design_handoff_sha256','project_id','bundle_sha256',
        'following_audit_sha256','following_capture_sha256','project_binding_sha256'].map(k=>[k,roster[k]])),...c,
        package_sha256:row.package_sha256,skill_sha256:skill.desired_skill_sha256,stage,setup_receipt:setup,
        setup_receipt_sha256:setup.receipt_sha256,setup_file_sha256:setupFile,observation_plan:plan,
        observation_plan_sha256:plan.plan_sha256,observation_plan_file_sha256:hashText(S.canonical(plan)+'\n'),hook_fragment_file_sha256:p('4'),
        exact_selected_project_audit_rechecked:true,fresh_read_only_setup_review_performed:true,native_observation_preparation_performed:true,
        client_started:false,settings_modified:false,project_change_performed:false,original_case_files_included:false,
        includes_private_instruction_text:false,coordinator_full_private_review_reconstructed:false,...flags},'preparation_sha256');
      const observationInputs=observationCustomizer?observationCustomizer({obs,plan,c,i,skill}):{events:[],outputPin:p('5')};
      const review=obs.review(plan,plan.plan_sha256,observationInputs.events,{closed_at_ms:2000,installed_skill_sha256_after:skill.desired_skill_sha256,
        output_file_sha256:observationInputs.outputPin,operator_confirmed_session_closed:true});
      const reviewJson=S.canonical(review)+'\n',reviewFilePin=hashText(reviewJson);
      const envelope=bundleBody(S.canonical,{plan,events:observationInputs.events,review,reviewJson,reviewFileSha:reviewFilePin});
      const observation={...envelope,bundle_sha256:await S.digest(envelope)};
      specs.push({preparation,preparationPin:preparation.preparation_sha256,observation,observationPin:observation.bundle_sha256,
        reviewPin:review.review_sha256,reviewFilePin,acceptance:null,reviewerId:'custodian',reviewRecordPin:p('3')});
    }
    fixture={basis,specs,names,fleetInputs:inputs,fleetLedger:ledger,fleetReport:r};return fixture;
  }
  async function withAcceptance(spec){
    const c=spec.preparation,a={reviewed_spec_sha256:p('0'),skill_sha256:c.skill_sha256,client_setup_sha256:c.setup_file_sha256,
      invocation_sha256:spec.reviewFilePin,output_sha256:p('5'),source_check_sha256:p('1'),source_state_sha256:p('2'),
      acceptance_rubric_sha256:c.review_rubric_sha256};
    const packet=await S.seal(A.PACKET,{items:[{blind_id:'blind_case',reference_description:'Opaque reference',importance:'standard',artifact_pins:a}],
      arm_labels_removed:true,private_mapping_included:false,blinding_verified:false,execution_authorized:false,external_sharing_authorized:false},'packet_sha256');
    const returned=await A.makeReturn(packet,packet.packet_sha256,'independent_reviewer',[{blind_id:'blind_case',disposition:'unresolved'}],true);
    return {...spec,acceptance:{packet,packetPin:packet.packet_sha256,blindId:'blind_case',returned,returnPin:returned.return_sha256,
      source:null,sourcePin:null,associationReviewPin:p('e')}};
  }
  async function entry(basis,spec){const returned=await V.makeCaseReturn(basis,spec,true);return {returned,returnPin:returned.return_sha256,spec};}
  return {setup,withAcceptance,entry,p,repin};
}
