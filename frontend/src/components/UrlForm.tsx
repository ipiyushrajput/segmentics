/**
 * The URL and job-options form, shared by the Realtime and Aging tabs.
 *
 * The playback URL is required; origin, CDN and SSAI are optional and, when present, pin a
 * defect to the first layer it appears on. Everything beyond the URL is folded away, so the
 * common path is one field and one button.
 *
 * The client a run identifies as is a platform profile (Chrome, Safari, Tizen, webOS, Roku,
 * …) or a custom User-Agent string. Where the form allows it (`multiPlatform`), several
 * platforms can be ticked: each one becomes its own run, so a CDN or packager that serves
 * one client differently from another shows up as a difference between those runs.
 */

import { useId, useState } from 'react'
import { CHECK_SETS, VPB_MODES } from '../lib/constants'
import { CUSTOM_UA_PROFILE, useUaProfiles, type UaProfile } from '../lib/uaProfiles'
import { Field, cx } from './ui'

export interface JobOptions {
  /** One profile id; empty means the default chosen in Settings. */
  ua_profile: string
  /** Every platform ticked in a multi-platform form; empty means `ua_profile` alone. */
  ua_profiles: string[]
  /** The exact string sent when the profile is `custom`. */
  custom_user_agent: string
  check_sets: string[]
  renditions: string[] | null
  record_evidence: boolean
  /** Write every segment of every analysed rendition to the recordings folder. */
  record_stream: boolean
  clear_keys: Record<string, string>
  vpb_mode: string | null
}

export interface UrlFormValue {
  playback_url: string
  origin_url: string
  cdn_url: string
  ssai_url: string
  channel_name: string
  options: JobOptions
}

export const emptyForm = (recordEvidence = false): UrlFormValue => ({
  playback_url: '',
  origin_url: '',
  cdn_url: '',
  ssai_url: '',
  channel_name: '',
  options: {
    ua_profile: '',
    ua_profiles: [],
    custom_user_agent: '',
    check_sets: [],
    renditions: null,
    record_evidence: recordEvidence,
    record_stream: false,
    clear_keys: {},
    vpb_mode: null,
  },
})

/** Strip empty comparison URLs and normalise the payload the API expects. */
export function toPayload(value: UrlFormValue): Record<string, unknown> {
  return {
    playback_url: value.playback_url.trim(),
    origin_url: value.origin_url.trim() || null,
    cdn_url: value.cdn_url.trim() || null,
    ssai_url: value.ssai_url.trim() || null,
    channel_name: value.channel_name.trim() || null,
    options: {
      ua_profile: value.options.ua_profile,
      custom_user_agent:
        value.options.ua_profile === CUSTOM_UA_PROFILE ? value.options.custom_user_agent.trim() : '',
      check_sets: value.options.check_sets,
      renditions: value.options.renditions,
      record_evidence: value.options.record_evidence,
      record_stream: value.options.record_stream,
      clear_keys: value.options.clear_keys,
      vpb_mode: value.options.vpb_mode,
    },
  }
}

/**
 * One payload per ticked platform. With more than one, each run's channel name carries the
 * platform, so the runs stay apart in Aging, Analysed channels and Reports.
 */
export function payloadsPerPlatform(
  value: UrlFormValue,
  profiles: UaProfile[],
): Record<string, unknown>[] {
  const chosen = value.options.ua_profiles
  if (chosen.length === 0) return [toPayload(value)]
  const label = (id: string) => profiles.find((profile) => profile.id === id)?.label ?? id
  const base = value.channel_name.trim() || value.playback_url.trim()
  return chosen.map((id) =>
    toPayload({
      ...value,
      channel_name: chosen.length > 1 ? `${base} · ${label(id)}` : value.channel_name,
      options: { ...value.options, ua_profile: id },
    }),
  )
}

/** True when the form names the custom profile but carries no string to send. */
export function missingCustomAgent(value: UrlFormValue): boolean {
  const usesCustom =
    value.options.ua_profile === CUSTOM_UA_PROFILE ||
    value.options.ua_profiles.includes(CUSTOM_UA_PROFILE)
  return usesCustom && value.options.custom_user_agent.trim().length === 0
}

function Toggle({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean
  onChange: (value: boolean) => void
  label: string
  disabled?: boolean
}) {
  return (
    <label
      className={cx(
        'flex cursor-pointer items-start gap-2.5 rounded-tile border px-3 py-2 text-small transition-colors duration-150',
        checked
          ? 'border-brand-200 bg-brand-50 text-brand-600'
          : 'border-surface-line bg-white text-ink-soft hover:border-surface-lineStrong',
        disabled && 'cursor-not-allowed opacity-50',
      )}
    >
      <input
        type="checkbox"
        className="mt-0.5 h-3.5 w-3.5 shrink-0 accent-brand-600"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        name={label}
        disabled={disabled}
      />
      <span className="leading-snug">{label}</span>
    </label>
  )
}

interface Props {
  value: UrlFormValue
  onChange: (value: UrlFormValue) => void
  disabled?: boolean
  /** What "Record stream" keeps: the whole run, or clips around each incident. */
  recordLabel?: string
  /** Let several platforms be ticked, one run each. */
  multiPlatform?: boolean
}

export function UrlForm({
  value,
  onChange,
  disabled,
  recordLabel = 'Record stream: every segment of every rendition',
  multiPlatform = false,
}: Props) {
  // Realtime and Aging both render this form and stay mounted, so every id is made unique to
  // its instance; a fixed id here appeared twice in the page.
  const uid = useId()
  const fid = (name: string) => `${uid}-${name}`
  const uaProfiles = useUaProfiles()
  const [expanded, setExpanded] = useState(false)
  const [showOptions, setShowOptions] = useState(false)
  const [keyPair, setKeyPair] = useState({ kid: '', key: '' })

  const set = (patch: Partial<UrlFormValue>) => onChange({ ...value, ...patch })
  const setOptions = (patch: Partial<JobOptions>) =>
    onChange({ ...value, options: { ...value.options, ...patch } })

  const togglePlatform = (id: string) => {
    const next = value.options.ua_profiles.includes(id)
      ? value.options.ua_profiles.filter((item) => item !== id)
      : [...value.options.ua_profiles, id]
    setOptions({ ua_profiles: next })
  }
  const customChosen = multiPlatform
    ? value.options.ua_profiles.includes(CUSTOM_UA_PROFILE)
    : value.options.ua_profile === CUSTOM_UA_PROFILE

  const toggleCheckSet = (id: string) => {
    const next = value.options.check_sets.includes(id)
      ? value.options.check_sets.filter((item) => item !== id)
      : [...value.options.check_sets, id]
    setOptions({ check_sets: next })
  }

  return (
    <div className="space-y-3">
      <div className="grid gap-3 lg:grid-cols-[1fr_260px]">
        <Field label="Playback URL" htmlFor={fid('playback-url')}>
          <input
            id={fid('playback-url')}
            className="input-mono"
            placeholder="https://cdn.example/live/channel/master.m3u8?hdnts=…"
            value={value.playback_url}
            onChange={(e) => set({ playback_url: e.target.value })}
            disabled={disabled}
            spellCheck={false}
          />
        </Field>
        <Field label="Channel name" htmlFor={fid('channel-name')}>
          <input
            id={fid('channel-name')}
            className="input"
            placeholder="My Channel 1"
            value={value.channel_name}
            onChange={(e) => set({ channel_name: e.target.value })}
            disabled={disabled}
          />
        </Field>
      </div>

      {multiPlatform ? (
        <fieldset>
          <legend className="field-label">
            Platforms: one run per platform ticked; none ticks the default from Settings
          </legend>
          <div className="flex flex-wrap gap-2">
            {uaProfiles.map((profile) => (
              <label
                key={profile.id}
                title={profile.user_agent || 'Enter the User-Agent string below'}
                className={cx(
                  'flex cursor-pointer items-center gap-2 rounded-tile border px-2.5 py-1 text-small',
                  value.options.ua_profiles.includes(profile.id)
                    ? 'border-brand-200 bg-brand-50 text-brand-600'
                    : 'border-surface-line bg-white text-ink-soft',
                  disabled && 'cursor-not-allowed opacity-50',
                )}
              >
                <input
                  type="checkbox"
                  className="h-3.5 w-3.5 accent-brand-600"
                  checked={value.options.ua_profiles.includes(profile.id)}
                  onChange={() => togglePlatform(profile.id)}
                  name={`platform_${profile.id}`}
                  disabled={disabled}
                />
                {profile.label}
              </label>
            ))}
          </div>
        </fieldset>
      ) : (
        <div className="grid gap-3 lg:grid-cols-[260px_1fr]">
          <Field label="Platform (User-Agent)" htmlFor={fid('ua-profile')}>
            <select
              id={fid('ua-profile')}
              className="input"
              value={value.options.ua_profile}
              onChange={(e) => setOptions({ ua_profile: e.target.value })}
              disabled={disabled}
            >
              {/* Empty means "whatever Settings says", resolved on the backend. */}
              <option value="">Default from Settings</option>
              {uaProfiles.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profile.label}
                </option>
              ))}
            </select>
          </Field>
          {!customChosen && value.options.ua_profile && (
            <p className="self-end truncate pb-2 font-mono text-micro text-ink-faint">
              {uaProfiles.find((profile) => profile.id === value.options.ua_profile)?.user_agent}
            </p>
          )}
        </div>
      )}
      {customChosen && (
        <Field label="Custom User-Agent (any CTV or device)" htmlFor={fid('custom-ua')}>
          <input
            id={fid('custom-ua')}
            className="input-mono"
            placeholder="Mozilla/5.0 (…) MyDevice/1.0"
            value={value.options.custom_user_agent}
            onChange={(e) => setOptions({ custom_user_agent: e.target.value })}
            disabled={disabled}
            spellCheck={false}
            maxLength={512}
          />
        </Field>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn-quiet" onClick={() => setExpanded((v) => !v)}>
          {expanded ? 'Hide' : 'Add'} origin, CDN and SSAI URLs
        </button>
        <button type="button" className="btn-quiet" onClick={() => setShowOptions((v) => !v)}>
          {showOptions ? 'Hide' : 'Show'} job options
        </button>
        <label
          className={cx(
            'flex cursor-pointer items-center gap-2 rounded-tile border px-2.5 py-1 text-small',
            value.options.record_stream
              ? 'border-pink-200 bg-pink-50 text-pink-600'
              : 'border-surface-line bg-white text-ink-soft',
            disabled && 'cursor-not-allowed opacity-50',
          )}
        >
          <input
            type="checkbox"
            className="h-3.5 w-3.5 accent-pink-500"
            checked={value.options.record_stream ?? false}
            onChange={(event) => setOptions({ record_stream: event.target.checked })}
            name="record_stream"
            disabled={disabled}
          />
          {recordLabel}
        </label>
        {value.options.check_sets.length > 0 && (
          <span className="chip-blue">{value.options.check_sets.length} extra check sets</span>
        )}
        {Object.keys(value.options.clear_keys).length > 0 && (
          <span className="chip-violet">
            {Object.keys(value.options.clear_keys).length} key pairs held
          </span>
        )}
      </div>

      {expanded && (
        <div className="grid gap-3 rounded-tile border border-surface-line bg-surface-raised p-4 lg:grid-cols-3">
          {(
            [
              ['origin_url', 'Origin URL'],
              ['cdn_url', 'CDN URL'],
              ['ssai_url', 'SSAI (MediaTailor) URL'],
            ] as const
          ).map(([field, label]) => (
            <Field key={field} label={label} htmlFor={fid(field)}>
              <input
                id={fid(field)}
                className="input-mono"
                value={value[field]}
                onChange={(e) => set({ [field]: e.target.value } as Partial<UrlFormValue>)}
                disabled={disabled}
                spellCheck={false}
              />
            </Field>
          ))}
        </div>
      )}
      {showOptions && (
        <div className="space-y-4 rounded-tile border border-surface-line bg-surface-raised p-4">
          <div className="grid gap-3 lg:grid-cols-2">
            <Field label="Virtual buffer sensitivity" htmlFor={fid('vpb-mode')}>
              <select
                id={fid('vpb-mode')}
                className="input"
                value={value.options.vpb_mode ?? ''}
                onChange={(e) => setOptions({ vpb_mode: e.target.value || null })}
                disabled={disabled}
              >
                <option value="">Use the configured default</option>
                {VPB_MODES.map((mode) => (
                  <option key={mode.id} value={mode.id}>
                    {mode.label}
                  </option>
                ))}
              </select>
            </Field>
            <div className="flex items-end">
              <Toggle
                checked={value.options.record_evidence}
                onChange={(record_evidence) => setOptions({ record_evidence })}
                disabled={disabled}
                label="Record evidence around each incident"
              />
            </div>
          </div>

          <fieldset>
            <legend className="field-label">Check sets: the baseline always runs</legend>
            <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {CHECK_SETS.map((set_) => (
                <Toggle
                  key={set_.id}
                  checked={value.options.check_sets.includes(set_.id)}
                  onChange={() => toggleCheckSet(set_.id)}
                  disabled={disabled}
                  label={set_.label}
                />
              ))}
            </div>
          </fieldset>

          <fieldset>
            <legend className="field-label">
              Clear keys for encrypted channels: held in memory, never stored or printed
            </legend>
            <div className="flex flex-wrap items-center gap-2">
              <input
                className="input-mono max-w-[220px]"
                placeholder="KID"
                aria-label="Key ID (KID), 32 hex characters"
                name="clear_key_kid"
                value={keyPair.kid}
                onChange={(e) => setKeyPair({ ...keyPair, kid: e.target.value })}
                disabled={disabled}
              />
              <input
                className="input-mono max-w-[220px]"
                placeholder="KEY"
                aria-label="Content key, 32 hex characters"
                name="clear_key_value"
                type="password"
                value={keyPair.key}
                onChange={(e) => setKeyPair({ ...keyPair, key: e.target.value })}
                disabled={disabled}
              />
              <button
                type="button"
                className="btn-ghost"
                disabled={disabled || !keyPair.kid || !keyPair.key}
                onClick={() => {
                  setOptions({
                    clear_keys: { ...value.options.clear_keys, [keyPair.kid]: keyPair.key },
                  })
                  setKeyPair({ kid: '', key: '' })
                }}
              >
                Add key
              </button>
            </div>
          </fieldset>
        </div>
      )}
    </div>
  )
}
