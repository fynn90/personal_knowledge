<script setup lang="ts">
/**
 * 通用下拉选择：基于 Reka UI Select 封装统一视觉、键盘交互与可访问性。
 *
 * 能力：
 * - 触发器复用全局 `.input` 样式，弹层使用卡片视觉与品牌色高亮；
 * - 支持 disabled、invalid 与 aria-describedby 关联；
 * - 通过 `update:modelValue` / `change` 事件由父组件受控。
 */

import {
  SelectContent,
  SelectIcon,
  SelectItem,
  SelectItemIndicator,
  SelectItemText,
  SelectPortal,
  SelectRoot,
  SelectTrigger,
  SelectValue,
  SelectViewport,
  type AcceptableValue,
} from 'reka-ui'

export interface SelectOption {
  value: string
  label: string
}

const props = withDefaults(
  defineProps<{
    /** 当前选中值 */
    modelValue: string
    /** 选项列表 */
    options: SelectOption[]
    /** 未选中时的占位文案 */
    placeholder?: string
    /** 是否禁用 */
    disabled?: boolean
    /** 触发器 id，供 FormField 关联 label */
    id?: string
    /** 是否处于校验错误态 */
    invalid?: boolean
    /** 描述元素 id 列表 */
    describedBy?: string
  }>(),
  {
    placeholder: '请选择',
    disabled: false,
    id: undefined,
    invalid: false,
    describedBy: undefined,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: string]
  change: [value: string]
}>()

/** 同步选中值；Reka UI 的值类型较宽，统一转为字符串 */
function handleValueChange(value: AcceptableValue) {
  if (value === undefined) return
  const next = String(value)
  emit('update:modelValue', next)
  emit('change', next)
}
</script>

<template>
  <SelectRoot
    :model-value="props.modelValue"
    :disabled="props.disabled"
    @update:model-value="handleValueChange"
  >
    <SelectTrigger
      :id="props.id"
      type="button"
      class="input group flex items-center justify-between gap-2 text-left"
      :class="props.disabled ? 'cursor-not-allowed opacity-60' : 'cursor-pointer'"
      :disabled="props.disabled"
      :aria-invalid="props.invalid"
      :aria-describedby="props.describedBy"
    >
      <SelectValue
        class="truncate data-[placeholder]:text-ink-400"
        :placeholder="props.placeholder"
      />
      <SelectIcon as-child>
        <i
          class="h-icon-all-arrow-down-o shrink-0 text-xs text-ink-400 transition-transform duration-150 group-data-[state=open]:rotate-180"
          aria-hidden="true"
        ></i>
      </SelectIcon>
    </SelectTrigger>

    <SelectPortal>
      <SelectContent
        position="popper"
        :side-offset="6"
        class="select-content z-[60] overflow-hidden rounded-xl border border-ink-200 bg-white p-1 shadow-raised"
      >
        <SelectViewport class="max-h-64 overflow-y-auto">
          <SelectItem
            v-for="option in props.options"
            :key="option.value"
            :value="option.value"
            class="relative flex select-none items-center rounded-lg py-2 pl-8 pr-3 text-sm text-ink-700 outline-none transition-colors data-[disabled]:pointer-events-none data-[disabled]:opacity-50 data-[highlighted]:bg-brand-50 data-[highlighted]:text-brand-700 data-[state=checked]:font-medium data-[state=checked]:text-brand-700"
          >
            <SelectItemIndicator class="absolute left-2 inline-flex items-center">
              <i class="h-icon-all-check text-sm" aria-hidden="true"></i>
            </SelectItemIndicator>
            <SelectItemText>{{ option.label }}</SelectItemText>
          </SelectItem>
        </SelectViewport>
      </SelectContent>
    </SelectPortal>
  </SelectRoot>
</template>
