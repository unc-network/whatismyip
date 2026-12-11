(function () {
  'use strict';

  const form = document.getElementById('tls-form');
  const input = document.getElementById('tls-hostname');
  const family = document.getElementById('tls-family');
  const submit = document.getElementById('tls-submit');
  const status = document.getElementById('tls-status');
  const results = document.getElementById('tls-results');
  const shareMenu = document.getElementById('tls-share');
  const shareToggle = document.getElementById('tls-share-toggle');
  const shareOptions = document.getElementById('tls-share-options');
  const shareStatus = document.getElementById('tls-share-status');
  let lastResult = null;

  function checkUrl(data) {
    const url = new URL(window.location.pathname, window.location.origin);
    url.searchParams.set('hostname', data.hostname + (data.port === 443 ? '' : ':' + data.port));
    url.searchParams.set('family', data.family);
    return url;
  }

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

  function browserSummary(policy, annotations) {
    const stale = (policy.source && policy.source.stale) || (policy.ca_key_policy_source && policy.ca_key_policy_source.stale) || annotations.some(function (match) { return match.notice && match.notice.stale; });
    return policy.summary + (stale && policy.status !== 'unknown' ? ' Policy evidence needs refreshing.' : '');
  }

  function renderBrowserTrust(policy, annotations) {
    document.getElementById('tls-browser-summary').textContent = browserSummary(policy, annotations);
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
    const url = checkUrl(data);
    window.history.replaceState({}, '', url.pathname + url.search);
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
      'Check link (runs a fresh check; campus network or VPN required): ' + checkUrl(data),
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

  function downloadBlob(blob, data, extension) {
    const url = URL.createObjectURL(blob);
    const link = element('a');
    link.href = url;
    link.download = data.hostname + '-certificates.' + extension;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  function wrapCanvasText(context, text, maxWidth) {
    const lines = [];
    let current = '';
    String(text).split(/\s+/).forEach(function (word) {
      const candidate = current ? current + ' ' + word : word;
      if (context.measureText(candidate).width <= maxWidth) {
        current = candidate;
        return;
      }
      if (current) lines.push(current);
      current = '';
      // Fingerprints and hostnames may contain no spaces.
      while (context.measureText(word).width > maxWidth && word.length > 1) {
        let end = 1;
        while (end < word.length && context.measureText(word.slice(0, end + 1)).width <= maxWidth) end += 1;
        lines.push(word.slice(0, end));
        word = word.slice(end);
      }
      current = word;
    });
    if (current) lines.push(current);
    return lines.length ? lines : [''];
  }

  function createResultCanvas(data) {
    const entries = [];
    let shortened = false;
    function add(style, text) {
      text = String(text);
      if (text.length > 1000) {
        text = text.slice(0, 999) + '…';
        shortened = true;
      }
      entries.push({ style: style, text: text });
    }
    add('title', 'TLS Certificate Results');
    add('heading', data.hostname + (data.port === 443 ? '' : ':' + data.port));
    add('meta', 'Checked: ' + displayDate(data.checked_at));
    add('meta', 'Observed endpoint: ' + data.address + ':' + data.port + ' · ' + data.family.toUpperCase());
    add('meta', 'Check link (fresh check; campus/VPN required): ' + checkUrl(data));
    add('summary', 'Trust path: ' + data.validation.status + ' · Hostname: ' + (data.hostname_match ? 'matches' : 'mismatch') + ' · Revocation: not checked');
    add('meta', 'TLS: ' + data.connection.tls_version + ' / ' + data.connection.cipher + ' · Trust bundle: ' + data.trust_store.label);
    if (data.findings.length || data.validation.error) add('heading', 'Findings');
    data.findings.forEach(function (finding) {
      add('body', (finding.severity === 'error' ? 'Issue' : finding.severity === 'warning' ? 'Notice' : 'Info') + ': ' + finding.message);
    });
    if (data.validation.error) add('body', 'Validation details: ' + data.validation.error);
    add('heading', 'Browser trust changes and CA notices');
    add('body', browserSummary(data.browser_trust, policyAnnotations(data.browser_trust)));
    policyAnnotations(data.browser_trust).forEach(function (match) {
      add('record', policyLabel(match) + ': ' + match.certificate);
      add('meta', match.in_validated_path ? 'In the validated path.' : 'Supplied only; not in the validated path.');
      if (match.explanation) add('body', match.explanation);
      add('body', match.action);
      if (match.kind === 'ca_key_algorithm') add('meta', 'Planned CA-key deadline: ' + match.key_policy.planned_ca_deadline);
      if (match.notice) match.notice.product_statements.forEach(function (statement) {
        add('meta', statement.product + ' · ' + statement.date + ': ' + statement.criterion);
      });
      match.constraints.forEach(function (constraint) {
        constraintFields(constraint).forEach(function (pair) { add('meta', pair[0] + ': ' + pair[1]); });
      });
    });
    add('meta', policyLimits(data.browser_trust));
    [['Server-supplied chain', data.supplied_chain], ['Validated trust path', data.verified_path]].forEach(function (section) {
      add('heading', section[0]);
      if (!section[1].length) add('body', 'No validated path available.');
      section[1].forEach(function (cert, index) {
        add('record', (index + 1) + '. ' + (cert.label || cert.subject) + ' · ' + dateStatus(cert));
        add('body', 'Issuer: ' + cert.issuer);
        add('meta', 'Valid: ' + displayDate(cert.not_before) + ' through ' + displayDate(cert.not_after));
        add('meta', 'Key: ' + cert.public_key + ' · Signature: ' + signature(cert));
        add('meta', 'Source: ' + (cert.source === 'trust_store' ? 'checker trust bundle' : 'server handshake'));
        add('meta', 'SHA-256: ' + cert.sha256);
      });
    });

    const canvas = document.createElement('canvas');
    canvas.width = 1200;
    const context = canvas.getContext('2d');
    if (!context) throw new Error('Canvas is unavailable');
    const padding = 56;
    const maxWidth = canvas.width - padding * 2;
    const styles = {
      title: { font: '700 38px "Open Sans", Arial, sans-serif', line: 48, before: 0, after: 4 },
      heading: { font: '700 24px "Open Sans", Arial, sans-serif', line: 34, before: 24, after: 8 },
      record: { font: '700 19px "Open Sans", Arial, sans-serif', line: 29, before: 14, after: 4 },
      summary: { font: '600 19px "Open Sans", Arial, sans-serif', line: 29, before: 22, after: 16 },
      body: { font: '400 19px "Open Sans", Arial, sans-serif', line: 29, before: 6, after: 4 },
      meta: { font: '400 17px "Open Sans", Arial, sans-serif', line: 26, before: 0, after: 3 }
    };
    const layout = [];
    let height = padding;
    entries.some(function (entry) {
      const style = styles[entry.style];
      context.font = style.font;
      const lines = wrapCanvasText(context, entry.text, maxWidth);
      const blockHeight = style.before + lines.length * style.line + style.after;
      // Leave room for limits and an explicit omission notice on large reports.
      if (height + blockHeight > 9600) {
        shortened = true;
        return true;
      }
      layout.push({ entry: entry, style: style, lines: lines });
      height += blockHeight;
      return false;
    });
    const footer = (shortened ? 'Some details are omitted from this image. ' : 'Summary image. ') +
      'Copy or download the text for the complete report. One endpoint observed from the application server. ' +
      'Browser-policy signals are advisory. Revocation, intermediate retrieval, SCT signatures, and complete browser/TLS configuration were not checked.';
    context.font = styles.meta.font;
    const footerLines = wrapCanvasText(context, footer, maxWidth);
    canvas.height = Math.ceil(height + 32 + footerLines.length * styles.meta.line + padding);
    const palette = getComputedStyle(document.documentElement);
    function color(name) { return palette.getPropertyValue(name).trim(); }
    const navy = color('--unc-navy');
    const muted = color('--unc-old-well-basin');
    context.fillStyle = color('--unc-white');
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.fillStyle = navy;
    context.fillRect(0, 0, 16, canvas.height);
    let y = padding;
    layout.forEach(function (item) {
      y += item.style.before;
      context.font = item.style.font;
      if (item.entry.style === 'summary') {
        context.fillStyle = color('--unc-cloud');
        context.fillRect(padding - 14, y - 10, maxWidth + 28, item.lines.length * item.style.line + 20);
      }
      context.fillStyle = item.entry.style === 'meta' ? muted : navy;
      item.lines.forEach(function (line) {
        context.fillText(line, padding, y + item.style.line - 6);
        y += item.style.line;
      });
      y += item.style.after;
    });
    y += 32;
    context.font = styles.meta.font;
    context.fillStyle = muted;
    footerLines.forEach(function (line) {
      context.fillText(line, padding, y + styles.meta.line - 6);
      y += styles.meta.line;
    });
    return canvas;
  }

  function resultImageBlob(data) {
    const fontsReady = document.fonts ? document.fonts.ready : Promise.resolve();
    return fontsReady.then(function () {
      return new Promise(function (resolve, reject) {
        createResultCanvas(data).toBlob(function (blob) {
          if (blob) resolve(blob);
          else reject(new Error('Unable to create image'));
        }, 'image/png');
      });
    });
  }

  async function shareImage(copy) {
    const data = lastResult;
    if (!data) return;
    closeShareMenu();
    setShareFeedback('Preparing result image…', data);
    const blobPromise = resultImageBlob(data);
    try {
      if (copy && navigator.clipboard && navigator.clipboard.write && window.ClipboardItem && window.isSecureContext) {
        try {
          // Initiate clipboard access during the click, including on Safari.
          await navigator.clipboard.write([new window.ClipboardItem({ 'image/png': blobPromise })]);
          setShareFeedback('Certificate result image copied.', data);
          return;
        } catch (_) {
          // A denied clipboard request still permits a local PNG download.
        }
      }
      downloadBlob(await blobPromise, data, 'png');
      setShareFeedback(copy ? 'Image copying is unavailable or was blocked, so the PNG was downloaded instead.' : 'Certificate result PNG downloaded.', data);
    } catch (_) {
      setShareFeedback('Unable to create the result image. Use Download report to save the text.', data);
    }
  }

  document.getElementById('tls-copy-image').addEventListener('click', function () { shareImage(true); });
  document.getElementById('tls-download-image').addEventListener('click', function () { shareImage(false); });

  function setShareMenuOpen(open) {
    shareOptions.hidden = !open;
    shareToggle.setAttribute('aria-expanded', String(open));
  }

  function closeShareMenu() {
    setShareMenuOpen(false);
    shareToggle.focus();
  }

  function setShareFeedback(message, data) {
    // An image/clipboard promise may finish after another check has started.
    if (lastResult === data) shareStatus.textContent = message;
  }

  function writeTextToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    const field = element('textarea');
    field.value = text;
    field.setAttribute('readonly', '');
    field.style.position = 'fixed';
    field.style.opacity = '0';
    document.body.append(field);
    field.select();
    try {
      return document.execCommand('copy') ? Promise.resolve() : Promise.reject(new Error('Copy command failed'));
    } catch (error) {
      return Promise.reject(error);
    } finally {
      field.remove();
      shareToggle.focus();
    }
  }

  shareToggle.addEventListener('click', function () {
    setShareMenuOpen(shareOptions.hidden);
  });
  document.addEventListener('click', function (event) {
    if (!shareMenu.contains(event.target)) setShareMenuOpen(false);
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && !shareOptions.hidden) {
      event.preventDefault();
      closeShareMenu();
    }
  });

  document.getElementById('tls-copy-link').addEventListener('click', async function () {
    const data = lastResult;
    if (!data) return;
    closeShareMenu();
    try {
      await writeTextToClipboard(checkUrl(data).toString());
      setShareFeedback('Check link copied. Opening it runs a fresh check; campus network or VPN required.', data);
    } catch (_) {
      setShareFeedback('Unable to copy the check link. Copy it from the address bar instead.', data);
    }
  });
  document.getElementById('tls-copy').addEventListener('click', async function () {
    const data = lastResult;
    if (!data) return;
    closeShareMenu();
    try {
      await writeTextToClipboard(reportText(data));
      setShareFeedback('Certificate results copied as text.', data);
    } catch (_) {
      setShareFeedback('Clipboard access is unavailable. Use Download report to save the text.', data);
    }
  });
  document.getElementById('tls-download').addEventListener('click', function () {
    if (!lastResult) return;
    closeShareMenu();
    downloadBlob(new Blob([reportText(lastResult)], { type: 'text/plain;charset=utf-8' }), lastResult, 'txt');
    setShareFeedback('Certificate report downloaded.', lastResult);
  });
  document.getElementById('tls-pem').addEventListener('click', function () {
    if (!lastResult) return;
    closeShareMenu();
    downloadBlob(new Blob([lastResult.supplied_chain.map(function (cert) { return cert.pem; }).join('')], { type: 'application/x-pem-file' }), lastResult, 'pem');
    setShareFeedback('Supplied PEM chain downloaded.', lastResult);
  });

  form.addEventListener('submit', async function (event) {
    event.preventDefault();
    submit.disabled = true;
    form.setAttribute('aria-busy', 'true');
    results.hidden = true;
    lastResult = null;
    setShareMenuOpen(false);
    shareStatus.textContent = '';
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

  const sharedParams = new URLSearchParams(window.location.search);
  const sharedHostname = sharedParams.get('hostname');
  const sharedFamily = sharedParams.get('family') || 'ipv4';
  const familyAllowed = sharedFamily === 'ipv4' ||
    (sharedFamily === 'ipv6' && Array.from(family.options || []).some(function (option) { return option.value === sharedFamily; }));
  if (sharedHostname && sharedHostname.length <= input.maxLength) {
    input.value = sharedHostname;
    if (familyAllowed) {
      family.value = sharedFamily;
      form.requestSubmit();
    } else {
      status.textContent = sharedFamily === 'ipv6'
        ? 'This shared link requests IPv6, which is not enabled. Use Check to run a new IPv4 check.'
        : 'This shared link has an unsupported connection type. Use Check to run a new check.';
    }
  }
}());
