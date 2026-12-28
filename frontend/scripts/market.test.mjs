import test from "node:test";
import assert from "node:assert/strict";
import { filingUrl, mergeListings, rollingQuarter, validMarket } from "../src/lib/market.ts";

const accession="0000000042-26-000010";
function fixture() {
  return {
    version:1, asOf:"2026-12-26", through:"2026-12-23", core:{ABC:42, OLD:83},
    listings:[
      {ticker:"ABC",cik:42,name:"Catalog issuer",exchange:"NYSE"},
      {ticker:"OLD",cik:93,name:"New issuer",exchange:"NYSE"},
      {ticker:"XYZ",cik:56,name:"Other issuer",exchange:"Nasdaq"},
    ],
    filings:{"42":[{form:"10-Q",date:"2026-12-23",accession}]},
    updates:{ABC:{ticker:"ABC",cik:42,quarter:"2026Q4",as_of:"2026-12-26",
      scope:"consolidated_company_revenue",window_start:"2026-10-01",window_end:"2026-12-31",
      status:"verified",fact:{accession,form:"10-Q",start:"2026-09-01",end:"2026-11-30",
        value:123,currency:"USD",filed:"2026-12-23",source_url:filingUrl(42,accession)}}}
  };
}

test("directory expands search without duplicating reviewed issuers or mixing recycled symbols",()=>{
  const market=fixture();
  const abc={ticker:"ABC",kind:"company"};
  assert.deepEqual(mergeListings(market,"abc",[abc]),[abc]);
  assert.equal(mergeListings(market,"Other iss",[])[0].ticker,"XYZ");
  const old=mergeListings(market,"OLD",[{ticker:"OLD",kind:"product"},abc]);
  assert.equal(old[0].listing.cik,93);
  assert.deepEqual(old.slice(1),[abc]);
  assert.deepEqual(mergeListings(undefined,"abc",[abc]),[abc]);
});

test("only safe SEC identifiers form links and rolling facts remain company-only",()=>{
  const m=fixture();
  assert.ok(validMarket(m));
  assert.equal(rollingQuarter(m,"ABC").fact.value,123);
  assert.equal(rollingQuarter(m,"XYZ"),undefined);
  m.updates.ABC.fact.source_url=filingUrl(93,accession);
  assert.equal(rollingQuarter(m,"ABC"),undefined);
  m.updates.ABC.fact.source_url=filingUrl(42,accession);
  m.core.ABC=99;
  assert.equal(rollingQuarter(m,"ABC"),undefined);
  m.filings["42"][0].accession="../other";
  assert.equal(validMarket(m),false);
});
