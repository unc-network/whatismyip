(function () {
  'use strict';

  const form = document.getElementById('tls-form');
  const input = document.getElementById('tls-hostname');
  const family = document.getElementById('tls-family');
  const submit = document.getElementById('tls-submit');
  const status = document.getElementById('tls-status');
  const results = document.getElementById('tls-results');
  let lastResult = null;

  // Certificate subjects, URLs, and validation errors are always text nodes.
  function element(tag, value, className) {
    const node = document.createElement(tag);
    if (value !== undefined && value !== null) node.textContent = String(value);
    if (className) node.className = className;
    return node;
  }

  function badge(text, severity) {
    const classes = { success: 'conn-badge-success', warning: 'conn-badge-warning', error: 'conn-badge-danger' };
    return element('span', text, classes[severity] || classes.warning);
  }

  function fields(container, pairs) {
    pairs.forEach(function (pair) {
      container.append(element('dt', pair[0]), element('dd', pair[1] || 'None', 'tls-break'));
    });
    return container;
  }

  function fieldList(pairs) {
    return fields(element('dl', null, 'tls-fields small'), pairs);
  }

  function expandable(title) {
    const details = element('details');
    details.append(element('summary', title));
    return details;
  }

  function displayDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toISOString().replace('T', ' ').replace(/\.\d{3}Z$/, ' UTC');
  }

  function signature(cert) {
    return (cert.signature_name || cert.signature_algorithm) + (cert.signature_hash ? ' / ' + cert.signature_hash : '');
  }

  function policyLabel(match) {
    if (match.kind === 'ca_key_algorithm') return 'Chrome P-256 CA deadline';
    if (match.kind === 'server_key_recommendation') return 'Website key migration recommended';
    if (match.kind === 'ca_transition_notice') return 'Issuer-reported CA transition';
    if (match.kind === 'root_constraint') return match.future_cutoff ? 'Upcoming Chrome SCT cutoff' : 'Published Chrome restriction';
    return 'Root-store difference';
  }

  function policyAnchor(index) {
    return 'tls-policy-' + index;
  }

  function policyAnnotations(policy) {
    return policy.matches.concat(policy.recommendations || []);
  }

  function dateStatus(cert) {
    if (cert.validity === 'expired') return 'Expired';
    if (cert.validity !== 'current') return 'Not yet valid';
    if (cert.expires_soon) {
      const days = cert.expires_in_days;
      return days === 0 ? 'Expires today' : 'Expires in ' + days + (days === 1 ? ' day' : ' days');
    }
    return 'Dates current';
  }

  function renderChain(id, chain, validated, policyMatches) {
    const list = document.getElementById(id);
    list.replaceChildren();
    chain.forEach(function (cert, index) {
      const item = element('li', null, 'tls-chain-item');
      const card = element('div', null, 'card shadow-sm');
      const body = element('div', null, 'card-body');
      const role = validated && index === chain.length - 1 ? 'Trust anchor' : index === 0 ? 'Website certificate' : 'CA certificate';
      body.append(element('div', (index + 1) + ' · ' + role, 'small text-muted mb-1'));
      body.append(element('h3', cert.label || cert.subject, 'h6 tls-break mb-2'));
      body.append(badge(dateStatus(cert), cert.validity !== 'current' ? 'error' : cert.expires_soon ? 'warning' : 'success'));
      policyMatches.forEach(function (match, matchIndex) {
        if (match.sha256 !== cert.sha256) return;
        const annotation = element('div', null, 'd-flex flex-wrap align-items-center gap-2 mt-2');
        annotation.append(badge(policyLabel(match), 'warning'));
        const link = element('a', 'View policy details', 'small');
        link.href = '#' + policyAnchor(matchIndex);
        annotation.append(link);
        body.append(annotation);
      });
      body.append(element('p', cert.source === 'trust_store' ? 'Source: checker trust bundle' : 'Source: server handshake', 'small mt-2 mb-2'));
      const overview = element('dl', null, 'tls-fields small mb-2');
      fields(overview, [
        ['Issuer', cert.issuer],
        ['Expires', displayDate(cert.not_after)],
        ['Public key', cert.public_key],
        ['Signature', signature(cert)]
      ]);
      body.append(overview);
      const details = expandable('Certificate details');
      const more = element('dl', null, 'tls-fields small mt-2 mb-0');
      fields(more, [
        ['Subject', cert.subject],
        ['Valid from', displayDate(cert.not_before)],
        ['Serial number', cert.serial_number],
        ['SHA-256 fingerprint', cert.sha256],
        ['DNS names', cert.dns_names.join('\n') + (cert.dns_names_truncated ? '\nAdditional names omitted.' : '')],
        ['Intermediate URLs', cert.issuer_urls.join('\n')],
        ['OCSP URLs', cert.ocsp_urls.join('\n')],
        ['CRL URLs', cert.crl_urls.join('\n')],
        ['Signature OID', cert.signature_algorithm],
        ['Embedded SCT timestamps (signatures not checked)', (cert.embedded_scts || []).map(function (sct) { return displayDate(sct.timestamp); }).join('\n')]
      ]);
      details.append(more);
      body.append(details);
      card.append(body);
      item.append(card);
      list.append(item);
    });
  }

  function policyEvidence(match) {
    const pairs = [['Certificate SHA-256', match.sha256]];
    if (match.key_policy) {
      pairs.push(
        ['Google announcement', match.key_policy.url],
        ['Announcement date', match.key_policy.statement_date],
        ['Evidence reviewed', match.key_policy.reviewed_on + (match.key_policy.stale ? ' · refresh needed' : '')]
      );
      if (match.key_policy.implementation_url) pairs.push(['Chromium verifier', match.key_policy.implementation_url]);
    }
    if (match.notice) {
      pairs.push(
        ['Notice source', match.notice.source_kind + ' · ' + match.notice.source_url],
        ['Statement date', match.notice.statement_date],
        ['Evidence reviewed', match.notice.reviewed_on + (match.notice.stale ? ' · refresh needed' : '')],
        ['Certificate identity source', match.notice.identity_source_url]
      );
      match.notice.product_statements.forEach(function (statement) {
        pairs.push([statement.product + ' · ' + statement.date, statement.criterion + '. ' + statement.detail]);
      });
    }
    return pairs;
  }

  function policySources(policy) {
    const pairs = [];
    if (policy.source) {
      pairs.push(
        ['Chrome root data', policy.source.url],
        ['Snapshot retrieved', displayDate(policy.source.retrieved_at)],
        ['Source SHA-256', policy.source.sha256],
        ['Freshness', policy.source.stale ? 'Refresh needed: older than 30 days or dated in the future.' : 'Snapshot within the last 30 days.']
      );
    }
    if (policy.ca_key_policy_source) {
      pairs.push(
        ['CA-key policy', policy.ca_key_policy_source.url],
        ['CA-key policy reviewed', policy.ca_key_policy_source.reviewed_on + (policy.ca_key_policy_source.stale ? ' · refresh needed' : '')],
        ['CA-key policy scope', policy.ca_key_policy_source.scope]
      );
      if (policy.ca_key_policy_source.implementation_url) pairs.push(['Chromium verifier', policy.ca_key_policy_source.implementation_url]);
    }
    return pairs;
  }

  function constraintFields(constraint) {
    const pairs = [];
    if (constraint.min_version) pairs.push(['Chrome versions', constraint.min_version + ' and newer']);
    if (constraint.max_version_exclusive) pairs.push(['Chrome versions', 'Before ' + constraint.max_version_exclusive]);
    if (constraint.sct_not_after) pairs.push(['SCT latest allowed', displayDate(constraint.sct_not_after)]);
    if (constraint.sct_all_after) pairs.push(['SCT lower bound', displayDate(constraint.sct_all_after)]);
    const versionOnly = /^(?:\s*(?:min_version|max_version_exclusive)\s*:\s*"[0-9.]+"\s*)+$/.test(constraint.raw || '');
    if (versionOnly) pairs.push(['This rule branch', 'No additional SCT cutoff. Other Chrome policies still apply.']);
    if (!pairs.length) pairs.push(['Published constraint', constraint.raw]);
    return pairs;
  }

  function policyLimits(policy) {
    return policy.limits + (policy.ca_notice_status === 'unavailable' ? ' Historical CA notice data is unavailable.' : '');
  }

  function renderBrowserTrust(policy, annotations) {
    const stale = (policy.source && policy.source.stale) || (policy.ca_key_policy_source && policy.ca_key_policy_source.stale) || annotations.some(function (match) { return match.notice && match.notice.stale; });
    document.getElementById('tls-browser-summary').textContent = policy.summary + (stale && policy.status !== 'unknown' ? ' Policy evidence needs refreshing.' : '');
    const matches = document.getElementById('tls-browser-matches');
    matches.replaceChildren();
    const recommendations = document.getElementById('tls-browser-recommendations');
    recommendations.replaceChildren();
    recommendations.hidden = !policy.recommendations.length;
    annotations.forEach(function (match, matchIndex) {
      const section = element('div', null, 'border-start ps-3 mb-3');
      section.id = policyAnchor(matchIndex);
      section.append(element('h3', match.certificate, 'h6 tls-break'));
      section.append(badge(policyLabel(match), 'warning'));
      section.append(element('p', match.in_validated_path ? 'In the validated path.' : 'Supplied only; not in the validated path.', 'small mt-2 mb-2'));
      if (match.explanation) section.append(element('p', match.explanation, 'small mb-2'));
      section.append(element('p', match.action, 'small'));
      if (match.kind === 'ca_key_algorithm') section.append(fieldList([['Planned CA-key deadline', match.key_policy.planned_ca_deadline]]));
      if (match.notice) {
        match.notice.product_statements.forEach(function (statement) {
          section.append(element('h4', statement.product + ' · ' + statement.date, 'h6'));
          section.append(element('p', statement.criterion, 'small'));
        });
      }
      if (match.constraints.length > 1) section.append(element('p', 'Alternative rule branches: all conditions within a branch apply.', 'small'));
      match.constraints.forEach(function (constraint) { section.append(fieldList(constraintFields(constraint))); });
      const evidence = expandable('Policy evidence');
      const source = fieldList(policyEvidence(match));
      source.classList.add('mt-2');
      evidence.append(source);
      match.constraints.forEach(function (constraint) { evidence.append(element('pre', constraint.raw, 'tls-break small')); });
      section.append(evidence);
      if (match.kind === 'server_key_recommendation') recommendations.append(section);
      else matches.append(section);
    });
    const source = document.getElementById('tls-browser-source');
    source.replaceChildren();
    fields(source, policySources(policy));
    document.getElementById('tls-browser-other').textContent = policy.other_products;
    document.getElementById('tls-browser-limits').textContent = policyLimits(policy);
  }

  function render(data) {
    lastResult = data;
    document.getElementById('tls-target').textContent = data.hostname + ' · ' + data.address + ':' + data.port + ' · ' + data.family.toUpperCase();
    document.getElementById('tls-badges').replaceChildren(
      badge(data.validation.status === 'valid' ? 'Trust path valid' : 'Trust path invalid', data.validation.status === 'valid' ? 'success' : 'error'),
      badge(data.hostname_match ? 'Hostname matches' : 'Hostname mismatch', data.hostname_match ? 'success' : 'error'),
      badge('Revocation not checked', 'warning'),
      badge({ upcoming_change: 'Upcoming Chrome policy change', review_required: 'Browser trust needs review', no_match: 'No matching Chrome restriction' }[data.browser_trust.status] || 'Browser trust unknown', data.browser_trust.status === 'no_match' ? 'success' : 'warning')
    );
    const connection = document.getElementById('tls-connection');
    connection.replaceChildren();
    fields(connection, [
      ['Checked at', displayDate(data.checked_at)],
      ['Connection', data.connection.tls_version + ' · ' + data.connection.cipher + ' · ' + data.connection.cipher_bits + '-bit cipher'],
      ['Duration', data.duration_ms + ' ms'],
      ['Trust bundle', data.trust_store.label],
      ['Bundle SHA-256', data.trust_store.sha256],
      ['Validation policy', data.trust_store.policy]
    ]);
    const findings = document.getElementById('tls-findings');
    findings.replaceChildren();
    data.findings.forEach(function (finding) {
      const item = element('li', null, 'mb-2');
      const label = finding.severity === 'error' ? 'Issue:' : finding.severity === 'warning' ? 'Notice:' : 'Info:';
      item.append(finding.severity === 'error' || finding.severity === 'warning' ? badge(label, finding.severity) : element('strong', label));
      item.append(document.createTextNode(' ' + finding.message));
      findings.append(item);
    });
    document.getElementById('tls-validation-details').hidden = !data.validation.error;
    document.getElementById('tls-validation-error').textContent = data.validation.error || '';
    document.getElementById('tls-findings-panel').hidden = data.findings.length === 0 && !data.validation.error;
    const annotations = policyAnnotations(data.browser_trust);
    renderBrowserTrust(data.browser_trust, annotations);
    renderChain('tls-supplied', data.supplied_chain, false, annotations);
    renderChain('tls-path', data.verified_path, true, annotations);
    document.getElementById('tls-comparison').style.setProperty('--tls-comparison-rows', Math.max(data.supplied_chain.length, data.verified_path.length, 1) + 2);
    document.getElementById('tls-no-path').hidden = data.verified_path.length !== 0;
    results.hidden = false;
    status.textContent = 'Certificate check complete. ' + (data.validation.status === 'valid' ? 'A trusted path was built.' : 'Trust-path validation failed.') + ' ' + data.browser_trust.summary + ' Revocation was not checked.';
  }

  function reportText(data) {
    const lines = [
      'TLS Certificate Diagnostics',
      'Hostname: ' + data.hostname,
      'Endpoint: ' + data.address + ':' + data.port + ' (' + data.family + ')',
      'Checked at: ' + data.checked_at,
      'Trust path: ' + data.validation.status,
      'Hostname match: ' + (data.hostname_match ? 'matches' : 'mismatch'),
      'Revocation: not checked',
      'TLS: ' + data.connection.tls_version + ' / ' + data.connection.cipher,
      'Trust bundle: ' + data.trust_store.label,
      'Bundle SHA-256: ' + data.trust_store.sha256,
      'Policy: ' + data.trust_store.policy,
      '', 'Browser trust changes',
      data.browser_trust.summary,
      data.browser_trust.other_products,
      policyLimits(data.browser_trust)
    ];
    policySources(data.browser_trust).forEach(function (pair) { lines.push(pair[0] + ': ' + pair[1]); });
    policyAnnotations(data.browser_trust).forEach(function (match) {
      lines.push('', policyLabel(match) + ': ' + match.certificate, 'In validated path: ' + match.in_validated_path);
      if (match.explanation) lines.push(match.explanation);
      lines.push(match.action);
      if (match.kind === 'ca_key_algorithm') lines.push('Planned CA-key deadline: ' + match.key_policy.planned_ca_deadline);
      policyEvidence(match).forEach(function (pair) { lines.push(pair[0] + ': ' + pair[1]); });
      match.constraints.forEach(function (constraint) { lines.push(constraint.raw); });
    });
    if (data.findings.length || data.validation.error) lines.push('', 'Findings');
    data.findings.forEach(function (finding) { lines.push(finding.severity + ': ' + finding.message); });
    if (data.validation.error) lines.push('Validation details: ' + data.validation.error);
    [['Server-supplied chain', data.supplied_chain], ['Validated trust path', data.verified_path]].forEach(function (section) {
      lines.push('', section[0]);
      if (!section[1].length) lines.push('No validated path available.');
      section[1].forEach(function (cert, index) {
        lines.push(
          (index + 1) + '. ' + cert.subject,
          '   Issuer: ' + cert.issuer,
          '   Source: ' + cert.source,
          '   Valid: ' + cert.not_before + ' through ' + cert.not_after,
          '   Date status: ' + dateStatus(cert),
          '   Public key: ' + cert.public_key,
          '   Signature: ' + signature(cert),
          '   SHA-256: ' + cert.sha256,
          '   DNS names: ' + cert.dns_names.join(', '),
          '   Intermediate URLs: ' + cert.issuer_urls.join(', '),
          '   OCSP URLs: ' + cert.ocsp_urls.join(', '),
          '   CRL URLs: ' + cert.crl_urls.join(', '),
          '   Embedded SCT timestamps (unverified): ' + (cert.embedded_scts || []).map(function (sct) { return sct.timestamp; }).join(', ')
        );
        policyAnnotations(data.browser_trust).forEach(function (match) {
          if (match.sha256 === cert.sha256) lines.push('   Policy: ' + policyLabel(match));
        });
      });
    });
    lines.push('', 'One endpoint observed from the application server. Browser-policy signals are advisory. No intermediate retrieval, revocation, SCT signature verification, or complete browser/TLS configuration assessment was performed.');
    return lines.join('\n');
  }

  function download(contents, extension, mime) {
    const url = URL.createObjectURL(new Blob([contents], { type: mime }));
    const link = element('a');
    link.href = url;
    link.download = lastResult.hostname + '-certificates.' + extension;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  document.getElementById('tls-copy').addEventListener('click', async function () {
    if (!lastResult) return;
    try {
      await navigator.clipboard.writeText(reportText(lastResult));
      status.textContent = 'Certificate report copied.';
    } catch (_) {
      status.textContent = 'Clipboard access is unavailable. Use Download report to save the text.';
    }
  });
  document.getElementById('tls-download').addEventListener('click', function () {
    if (lastResult) download(reportText(lastResult), 'txt', 'text/plain;charset=utf-8');
  });
  document.getElementById('tls-pem').addEventListener('click', function () {
    if (lastResult) download(lastResult.supplied_chain.map(function (cert) { return cert.pem; }).join(''), 'pem', 'application/x-pem-file');
  });

  form.addEventListener('submit', async function (event) {
    event.preventDefault();
    submit.disabled = true;
    form.setAttribute('aria-busy', 'true');
    results.hidden = true;
    lastResult = null;
    const spinner = element('i', null, 'fa-solid fa-spinner fa-spin me-1');
    spinner.setAttribute('aria-hidden', 'true');
    status.replaceChildren(spinner, document.createTextNode('Checking the website certificate and trust path…'));
    const controller = new AbortController();
    const timer = setTimeout(function () { controller.abort(); }, 20000);
    try {
      const response = await fetch(form.dataset.endpoint, {
        method: 'POST',
        cache: 'no-store',
        signal: controller.signal,
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
        body: JSON.stringify({ hostname: input.value, family: family.value })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'The certificate check failed.');
      render(data);
    } catch (error) {
      status.textContent = error.name === 'AbortError' ? 'The certificate check timed out. You can try again.' : error.message;
    } finally {
      clearTimeout(timer);
      submit.disabled = false;
      form.removeAttribute('aria-busy');
    }
  });
}());
